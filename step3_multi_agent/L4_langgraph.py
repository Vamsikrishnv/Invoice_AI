# L4_langgraph.py
import os, io, sqlite3, re, json
from dotenv import load_dotenv
from PyPDF2 import PdfReader
from boxsdk import Client, OAuth2
from google import genai
from langgraph.graph import StateGraph, START, END

# -------------------------------------------------------------------
# Config
# -------------------------------------------------------------------
load_dotenv()

MODEL = "gemini-2.5-flash"
DB_PATH = "multi_invoices.db"

BOX_FOLDER_ID = os.getenv("BOX_FOLDER_ID")
BOX_DEV_TOKEN = os.getenv("BOX_DEVELOPER_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not (GEMINI_KEY and BOX_FOLDER_ID and BOX_DEV_TOKEN):
    raise RuntimeError("Missing env vars: BOX_FOLDER_ID / BOX_DEV_TOKEN / GEMINI_API_KEY")

genai_client = genai.Client(api_key=GEMINI_KEY)
box = Client(OAuth2(client_id=None, client_secret=None, access_token=BOX_DEV_TOKEN))

# -------------------------------------------------------------------
# Helpers
# -------------------------------------------------------------------
def fetch_pdfs():
    """Fetch all PDFs from the Box folder."""
    items = box.folder(BOX_FOLDER_ID).get_items(limit=100)
    pdfs = []
    for it in items:
        if it.type == "file" and it.name.lower().endswith(".pdf"):
            pdfs.append((it.name, box.file(it.id).content()))
    return pdfs

def pdf_to_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join([p.extract_text() or "" for p in reader.pages])

def parse_json_safe(raw: str):
    try:
        return json.loads(raw)
    except:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except:
                return {}
        return {}

def extract_invoice(text: str):
    """Ask Gemini to extract invoice fields."""
    prompt = f"""
    Extract this JSON only:
    {{
      "client_name": <string>,
      "invoice_amount": <float>,
      "product_name": <string>
    }}
    Text:
    {text}
    """
    r = genai_client.models.generate_content(model=MODEL, contents=prompt)
    return parse_json_safe(r.candidates[0].content.parts[0].text)

def validate_record(rec: dict):
    out = {}
    try:
        out["client_name"] = rec.get("client_name", "").strip()
        out["invoice_amount"] = float(rec.get("invoice_amount", 0))
        out["product_name"] = rec.get("product_name", "").strip()
    except Exception as e:
        return None
    return out if out["client_name"] and out["invoice_amount"] > 0 else None

def upsert_invoice(file, client, amount, product):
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
    print(f"[db upsert] {file} -> {client}, {amount}, {product}")

# -------------------------------------------------------------------
# LangGraph nodes
# -------------------------------------------------------------------
def read_pdfs(state):
    pdfs = fetch_pdfs()
    return {"files": [n for n, _ in pdfs], "texts": [pdf_to_text(b) for _, b in pdfs]}

def parse_texts(state):
    files, texts = state["files"], state["texts"]
    parsed = []
    for f, t in zip(files, texts):
        parsed.append({"file": f, "record": extract_invoice(t)})
    return {"parsed": parsed}

def validate_records(state):
    valid, invalid = [], []
    for item in state["parsed"]:
        rec = validate_record(item["record"])
        if rec:
            valid.append({"file": item["file"], "record": rec})
        else:
            invalid.append(item)
    return {"valid": valid, "invalid": invalid}

def write_db(state):
    for v in state["valid"]:
        r = v["record"]
        upsert_invoice(v["file"], r["client_name"], r["invoice_amount"], r["product_name"])
    return {"written": len(state["valid"])}

def summarize_db(state: dict) -> dict:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*), SUM(amount) FROM invoices")
    total, amt = cur.fetchone()
    conn.close()
    return {"summary": f"Database has {total} invoices worth ${amt}"}


def analytics_db(state: dict) -> dict:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT client, SUM(amount) as s FROM invoices GROUP BY client ORDER BY s DESC LIMIT 1")
    top_client = cur.fetchone()
    cur.execute("SELECT product, SUM(amount) as s FROM invoices GROUP BY product ORDER BY s DESC LIMIT 1")
    top_product = cur.fetchone()
    conn.close()

    # ✅ Merge into existing state instead of replacing
    return {
        **state,
        "analytics": {
            "top_client": top_client,
            "top_product": top_product
        }
    }


# -------------------------------------------------------------------
# Build workflow
# -------------------------------------------------------------------
wf = StateGraph(dict)
wf.add_node("read_pdfs", read_pdfs)
wf.add_node("parse_texts", parse_texts)
wf.add_node("validate_records", validate_records)
wf.add_node("write_db", write_db)
wf.add_node("summarize_db", summarize_db)
wf.add_node("analytics_db", analytics_db)

wf.add_edge(START, "read_pdfs")
wf.add_edge("read_pdfs", "parse_texts")
wf.add_edge("parse_texts", "validate_records")
wf.add_edge("validate_records", "write_db")
wf.add_edge("write_db", "summarize_db")
wf.add_edge("summarize_db", "analytics_db")
wf.add_edge("analytics_db", END)

app = wf.compile()

# -------------------------------------------------------------------
# Run
# -------------------------------------------------------------------
if __name__ == "__main__":
    print(">>> Running invoice pipeline...")
    try:
        res = app.invoke({})
        print("[pipeline ok]")
        print("Summary:", res.get("summary", "No summary available"))
        print("Analytics:", res.get("analytics", {}))
    except Exception as e:
        print("[pipeline error]", str(e))
