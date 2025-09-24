# L4_crewai.py
# -----------------------------------------------
# CrewAI multi-agent pipeline (no Chroma needed)
# -----------------------------------------------

# ---- import-time stubs to keep CrewAI lightweight ----
# CrewAI tries to import ChromaDB, onnxruntime, litellm, etc.
# We stub just enough so those imports succeed without installing them.
# --- Minimal stubs so CrewAI won't require ChromaDB/RAG on import ---
# --- Robust stubs so CrewAI won't require ChromaDB/RAG/appdirs on import ---
import sys, types, os

def _mkmod(name: str):
    m = types.ModuleType(name)
    sys.modules[name] = m
    return m

# appdirs (CrewAI uses this for paths)
if "appdirs" not in sys.modules:
    appdirs = _mkmod("appdirs")
    def user_data_dir(*args, **kwargs): return "."
    def site_data_dir(*args, **kwargs): return "."
    appdirs.user_data_dir = user_data_dir
    appdirs.site_data_dir = site_data_dir

# chromadb root + config
chroma = _mkmod("chromadb")
chroma_config = _mkmod("chromadb.config")
class _Settings:
    def __init__(self, *a, **k): pass
chroma_config.Settings = _Settings

# chromadb.api and friends
chroma_api = _mkmod("chromadb.api")
chroma_api_configuration = _mkmod("chromadb.api.configuration")
# provide a dummy interface type CrewAI might expect to import/use
class _Dummy:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return _Dummy()
    def __iter__(self): return iter(())
    def __getattr__(self, name): return _Dummy()

# Anything CrewAI imports from types should just exist
chroma_api_types = _mkmod("chromadb.api.types")
# Pre-declare a few known names CrewAI imports
for _n in [
    "CollectionMetadata", "EmbeddingFunction", "Include", "GetResult",
    "QueryResult", "Metadata", "Where", "WhereDocument", "ScalarEncoding",
    # add more names here if logs show new ones
]:
    setattr(chroma_api_types, _n, _Dummy)

# Catch-all: any missing attribute returns a benign placeholder
def _types___getattr__(name):  # PEP 562 works on modules
    return _Dummy
chroma_api_types.__getattr__ = _types___getattr__

# Also make chromadb.api.* attributes resolve cleanly
def _api___getattr__(name):
    return _Dummy()
chroma_api.__getattr__ = _api___getattr__
chroma_api_configuration.__getattr__ = _api___getattr__

# Optional heavy deps CrewAI may import; stub them
for _name in ["onnxruntime", "litellm", "pdfplumber", "portalocker"]:
    if _name not in sys.modules:
        _mkmod(_name)

# Tell CrewAI not to initialize its knowledge/RAG flows
os.environ.setdefault("CREWAI_KNOWLEDGE_DISABLED", "1")


def _ensure_module(name: str):
    if name not in sys.modules:
        sys.modules[name] = types.ModuleType(name)
    return sys.modules[name]

# chromadb and submodules CrewAI touches
chromadb = _ensure_module("chromadb")
chromadb_config = _ensure_module("chromadb.config")
chromadb_api = _ensure_module("chromadb.api")
chromadb_api_configuration = _ensure_module("chromadb.api.configuration")

# Add dummy symbols that CrewAI expects
setattr(chromadb_config, "Settings", object)
setattr(chromadb_api, "ClientAPI", object)
setattr(chromadb_api, "AsyncClientAPI", object)
setattr(chromadb_api_configuration, "CollectionConfigurationInterface", object)

# other optional deps
_ensure_module("onnxruntime")
_ensure_module("litellm")
_ensure_module("pdfplumber")
_ensure_module("portalocker")
# appdirs: CrewAI uses it to create a data dir. Return a usable local path.
appdirs = _ensure_module("appdirs")
def _user_data_dir(*args, **kwargs):
    return os.path.join(os.getcwd(), ".crewai_data")
appdirs.user_data_dir = _user_data_dir

# ---- real imports ----
import io, json, re, sqlite3
from typing import List, Tuple, Dict, Any
from dotenv import load_dotenv
from google import genai
from boxsdk import Client, OAuth2
from PyPDF2 import PdfReader

from crewai import Agent, Task, Crew
from pydantic import BaseModel, Field

# ---------- Config / Clients ----------
load_dotenv()
MODEL = "gemini-2.5-flash"
BOX_FOLDER_ID = os.getenv("BOX_FOLDER_ID")
BOX_DEV_TOKEN = os.getenv("BOX_DEVELOPER_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
DB_PATH = os.getenv("MULTI_DB_PATH", "multi_invoices.db")

if not (GEMINI_KEY and BOX_FOLDER_ID and BOX_DEV_TOKEN):
    raise RuntimeError("Missing .env values (GEMINI_API_KEY / BOX_FOLDER_ID / BOX_DEVELOPER_TOKEN)")

genai_client = genai.Client(api_key=GEMINI_KEY)
box = Client(OAuth2(client_id=None, client_secret=None, access_token=BOX_DEV_TOKEN))

# ---------- Helpers (tools) ----------
def fetch_box_pdf_bytes_list() -> List[Tuple[str, bytes]]:
    items = box.folder(BOX_FOLDER_ID).get_items(limit=1000)
    out = []
    for it in items:
        if it.type == "file" and it.name.lower().endswith(".pdf"):
            out.append((it.name, box.file(it.id).content()))
    return out

def pdf_text_from_bytes(data: bytes) -> str:
    with io.BytesIO(data) as bio:
        reader = PdfReader(bio)
        return "".join((p.extract_text() or "") for p in reader.pages)

def parse_json_loose(s: str) -> Dict[str, Any]:
    try:
        return json.loads(s)
    except Exception:
        m = re.search(r"\{.*\}", s, re.DOTALL)
        if m:
            return json.loads(m.group())
        return {"error": "invalid json"}

def extract_invoice_struct(text: str) -> Dict[str, Any]:
    prompt = f"""
    Extract ONLY this JSON:
    {{
      "client_name": <string>,
      "invoice_amount": <float>,
      "product_name": <string>
    }}
    Text:
    {text}
    """
    r = genai_client.models.generate_content(model=MODEL, contents=prompt)
    out = r.candidates[0].content.parts[0].text
    return parse_json_loose(out)

def validate_struct(rec: Dict[str, Any]) -> Dict[str, Any]:
    errs = []
    if not rec.get("client_name"):
        errs.append("client_name missing")
    if rec.get("invoice_amount") in (None, "", []):
        errs.append("invoice_amount missing")
    else:
        try:
            rec["invoice_amount"] = float(rec["invoice_amount"])
        except Exception:
            errs.append("invoice_amount not numeric")
    if errs:
        return {"error": "; ".join(errs)}
    return rec

def upsert_invoice(file: str, client: str, amount: float, product: str):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True) if os.path.dirname(DB_PATH) else None
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS invoices (
          file TEXT PRIMARY KEY,
          client TEXT,
          amount REAL,
          product TEXT
        )
    """)
    cur.execute("""
      INSERT INTO invoices (file, client, amount, product)
      VALUES (?, ?, ?, ?)
      ON CONFLICT(file) DO UPDATE SET
        client=excluded.client,
        amount=excluded.amount,
        product=excluded.product
    """, (file, client, amount, product))
    conn.commit()
    conn.close()

# ---------- Agent tool wrappers ----------
def reader_tool() -> List[Tuple[str, str]]:
    buf_list = fetch_box_pdf_bytes_list()
    return [(name, pdf_text_from_bytes(b)) for name, b in buf_list if b]

def parser_tool(text: str) -> Dict[str, Any]:
    return extract_invoice_struct(text)

def validator_tool(rec: Dict[str, Any]) -> Dict[str, Any]:
    return validate_struct(rec)

def writer_tool(file: str, rec: Dict[str, Any]) -> str:
    upsert_invoice(file, rec["client_name"], rec["invoice_amount"], rec.get("product_name", ""))
    return "ok"

# ---------- CrewAI agents ----------
Reader = Agent(
    role="Reader Agent",
    goal="Load PDF files from Box and provide their plain text.",
    backstory="You fetch documents from Box and transcribe them into text.",
    verbose=True,
    allow_delegation=False
)

Parser = Agent(
    role="Parser Agent",
    goal="Extract client_name, invoice_amount, product_name from text.",
    backstory="You are precise at pulling structured fields from messy text.",
    verbose=True,
    allow_delegation=False
)

Validator = Agent(
    role="Validator Agent",
    goal="Ensure records contain correct types and mandatory fields.",
    backstory="You are strict about schema validity.",
    verbose=True,
    allow_delegation=False
)

Writer = Agent(
    role="Writer Agent",
    goal="Persist valid records to SQLite DB.",
    backstory="You safely upsert rows into the multi_invoices.db.",
    verbose=True,
    allow_delegation=False
)

# ---------- Pydantic outputs ----------
class ReadOutput(BaseModel):
    files: List[str] = Field(default_factory=list)
    texts: List[str] = Field(default_factory=list)

class ParseOutput(BaseModel):
    file: str
    record: Dict[str, Any]

# ---------- Tasks ----------
def task_read_files(_input=None):
    pairs = reader_tool()
    result = ReadOutput(files=[n for n, _ in pairs], texts=[t for _, t in pairs]).model_dump()
    print(f"Read {len(result['files'])} PDF(s) from Box")
    return result

def task_parse_records(context):
    files, texts = context["files"], context["texts"]
    results = []
    for f, t in zip(files, texts):
        rec = parser_tool(t)
        results.append(ParseOutput(file=f, record=rec).model_dump())
    print(f"Parsed {len(results)} record(s) with LLM")
    return {"parsed": results}

def task_validate_and_write(context):
    parsed = context["parsed"]
    ok, bad = 0, 0
    for item in parsed:
        rec = validator_tool(item["record"])
        if "error" in rec:
            print(f"⚠️ {item['file']} validation: {rec['error']}")
            bad += 1
            continue
        writer_tool(item["file"], rec)
        ok += 1
    print(f"Wrote {ok} valid record(s); {bad} failed")
    return {"written": ok, "failed": bad}

read_task = Task(
    description="Read invoice PDFs from Box and produce arrays of filenames and texts.",
    agent=Reader,
    func=task_read_files,
    output_keys=["files", "texts"]
)

parse_task = Task(
    description="Parse texts into structured JSON records.",
    agent=Parser,
    func=task_parse_records,
    context_keys=["files", "texts"],
    output_keys=["parsed"]
)

validate_write_task = Task(
    description="Validate each record and write valid ones to SQLite.",
    agent=Validator,   # Writer is called inside
    func=task_validate_and_write,
    context_keys=["parsed"],
    output_keys=["written", "failed"]
)

crew = Crew(
    agents=[Reader, Parser, Validator, Writer],
    tasks=[read_task, parse_task, validate_write_task],
    verbose=True
)

if __name__ == "__main__":
    print("🚀 CrewAI multi-agent starting…")
    result = crew.kickoff()
    print("✅ CrewAI run complete:", result)

    # Summary from DB
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*), SUM(amount) FROM invoices")
    total, amt = cur.fetchone()
    print(f"\n📊 DB({DB_PATH}) → total={total}, sum=${amt}")
    cur.execute("SELECT client, COUNT(*), SUM(amount) FROM invoices GROUP BY client")
    for client, c, s in cur.fetchall():
        print(f"- {client}: {c} totaling ${s}")
    conn.close()
