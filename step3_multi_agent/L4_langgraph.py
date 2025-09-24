# L4_langgraph.py
# ------------------------------------------------
# LangGraph pipeline: read -> parse -> validate -> write
# ------------------------------------------------

import os, io, json, re, sqlite3
from typing import List, Dict, Any, Tuple, TypedDict
from dotenv import load_dotenv
from google import genai
from boxsdk import Client, OAuth2
from PyPDF2 import PdfReader

from langgraph.graph import StateGraph, END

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

# ---------- State ----------
class State(TypedDict, total=False):
    files: List[str]
    texts: List[str]
    parsed: List[Dict[str, Any]]
    valid: List[Dict[str, Any]]
    invalid: List[Dict[str, Any]]
    written: int

# ---------- Helpers ----------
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

# ---------- Nodes ----------
def read_pdfs(state: State) -> State:
    pairs = fetch_box_pdf_bytes_list()
    files = [n for n, _ in pairs]
    texts = [pdf_text_from_bytes(b) for _, b in pairs]
    print(f"[read_pdfs] {len(files)} file(s)")
    return {"files": files, "texts": texts}

def parse_texts(state: State) -> State:
    files = state.get("files", [])
    texts = state.get("texts", [])
    parsed: List[Dict[str, Any]] = []
    for f, t in zip(files, texts):
        rec = extract_invoice_struct(t)
        parsed.append({"file": f, "record": rec})
    print(f"[parse_texts] parsed {len(parsed)} record(s)")
    return {"parsed": parsed}

def validate_records(state: State) -> State:
    parsed = state.get("parsed", [])
    valid, invalid = [], []
    for item in parsed:
        rec = validate_struct(item["record"])
        if "error" in rec:
            invalid.append({"file": item["file"], "error": rec["error"]})
        else:
            valid.append({"file": item["file"], "record": rec})
    print(f"[validate_records] valid={len(valid)}, invalid={len(invalid)}")
    return {"valid": valid, "invalid": invalid}

def write_db(state: State) -> State:
    valid = state.get("valid", [])
    written = 0
    for item in valid:
        f = item["file"]
        r = item["record"]
        upsert_invoice(f, r["client_name"], r["invoice_amount"], r.get("product_name", ""))
        written += 1
    print(f"[write_db] wrote {written} row(s)")
    return {"written": written}

# ---------- Graph wiring ----------
def build_app():
    workflow = StateGraph(State)
    workflow.add_node("read_pdfs", read_pdfs)
    workflow.add_node("parse_texts", parse_texts)
    workflow.add_node("validate_records", validate_records)
    workflow.add_node("write_db", write_db)

    workflow.set_entry_point("read_pdfs")
    workflow.add_edge("read_pdfs", "parse_texts")
    workflow.add_edge("parse_texts", "validate_records")
    workflow.add_edge("validate_records", "write_db")
    workflow.add_edge("write_db", END)

    return workflow.compile()

if __name__ == "__main__":
    app = build_app()
    print("🚀 LangGraph run starting…")
    final_state: State = app.invoke({})
    print("✅ LangGraph run complete:", final_state)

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
