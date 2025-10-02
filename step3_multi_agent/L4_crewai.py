# ---------------------------------------------------------
# L4_crewai.py - Multi-Agent Invoice Pipeline (CrewAI)
# ---------------------------------------------------------
# Purpose:
#   1. Read PDF invoices from Box folder
#   2. Extract text from PDFs
#   3. Parse key invoice details (client_name, amount, product)
#   4. Validate and save records into SQLite database
#
# Note:
#   CrewAI internally tries to import ChromaDB. Since we are
#   not using it here, we stub it (fake import) to avoid errors.
# ---------------------------------------------------------

import sys, types

# ---- STUB chromadb (avoid ImportError) ----
chromadb_mod = types.ModuleType("chromadb")
chromadb_config = types.ModuleType("chromadb.config")
sys.modules["chromadb"] = chromadb_mod
sys.modules["chromadb.config"] = chromadb_config

# ---------------------------------------------------------
# Standard + Third Party Libraries
# ---------------------------------------------------------
import os, io, json, re, sqlite3
from typing import List, Tuple, Dict, Any

from dotenv import load_dotenv
from boxsdk import Client, OAuth2
from PyPDF2 import PdfReader
from google import genai   # Google GenAI client

# CrewAI imports
from crewai import Agent, Task, Crew
from pydantic import BaseModel, Field

# ---------------------------------------------------------
# Load Configuration
# ---------------------------------------------------------
load_dotenv()

MODEL = "gemini-2.5-flash"
BOX_FOLDER_ID = os.getenv("BOX_FOLDER_ID")
BOX_DEV_TOKEN = os.getenv("BOX_DEVELOPER_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not (GEMINI_KEY and BOX_FOLDER_ID and BOX_DEV_TOKEN):
    raise RuntimeError("Missing .env values (GEMINI_API_KEY / BOX_FOLDER_ID / BOX_DEVELOPER_TOKEN)")

# Initialize external clients
genai_client = genai.Client(api_key=GEMINI_KEY)
box = Client(OAuth2(client_id=None, client_secret=None, access_token=BOX_DEV_TOKEN))

DB_PATH = "multi_invoices.db"

# ---------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------

def fetch_box_pdf_bytes_list() -> List[Tuple[str, bytes]]:
    """Fetch PDF files from Box folder and return [(filename, bytes)]."""
    items = box.folder(BOX_FOLDER_ID).get_items(limit=1000)
    out = []
    for it in items:
        if it.type == "file" and it.name.lower().endswith(".pdf"):
            out.append((it.name, box.file(it.id).content()))
    return out


def pdf_text_from_bytes(data: bytes) -> str:
    """Extract plain text from PDF bytes using PyPDF2."""
    with io.BytesIO(data) as bio:
        reader = PdfReader(bio)
        return "".join([p.extract_text() or "" for p in reader.pages])


def parse_json_loose(s: str) -> Dict[str, Any]:
    """Try to safely parse JSON. If invalid, extract substring."""
    try:
        return json.loads(s)
    except:
        m = re.search(r"\{.*\}", s, re.DOTALL)
        if m:
            return json.loads(m.group())
        return {"error": "invalid json"}


def extract_invoice_struct(text: str) -> Dict[str, Any]:
    """Ask GenAI to extract invoice fields into structured JSON."""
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
    """Ensure the extracted record has valid fields."""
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
    """, (file, client, amount, product))   # <-- Closing parenthesis was missing here
    conn.commit()
    conn.close()
