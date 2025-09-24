import os, io, json, re, sqlite3
from dotenv import load_dotenv
from google import genai
from boxsdk import Client, OAuth2
from PyPDF2 import PdfReader

# --- Load secrets ---
load_dotenv()

# --- CONFIG ---
MODEL = "gemini-2.5-flash"
BOX_FOLDER_ID = os.getenv("BOX_FOLDER_ID")
BOX_DEV_TOKEN = os.getenv("BOX_DEVELOPER_TOKEN")   # quick-start token
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_KEY:
    raise RuntimeError("❌ GEMINI_API_KEY missing in .env")
if not BOX_FOLDER_ID or not BOX_DEV_TOKEN:
    raise RuntimeError("❌ BOX_FOLDER_ID or BOX_DEVELOPER_TOKEN missing in .env")

# --- Clients ---
client = genai.Client(api_key=GEMINI_KEY)

# ✅ Simple Developer Token auth (no refresh)
oauth = OAuth2(
    client_id=None,
    client_secret=None,
    access_token=BOX_DEV_TOKEN
)
box = Client(oauth)
box._oauth.refresh = lambda _: (BOX_DEV_TOKEN, None)  # <-- stops SDK from trying refresh



# --- Helpers ---
def parse_json(content: str):
    """Try to safely parse LLM output into JSON."""
    try:
        return json.loads(content)
    except:
        m = re.search(r"\{.*\}", content, re.DOTALL)
        if m:
            return json.loads(m.group())
    return {"error": "invalid response"}

def extract_invoice_struct(file_name: str, text: str):
    """Send invoice text to Gemini and get structured JSON."""
    prompt = f"""
    You are an invoice extractor. From the given text, extract:
    - client_name (string)
    - invoice_amount (float)
    - product_name (string)
    Return ONLY JSON with keys: client_name, invoice_amount, product_name.
    Text:
    {text}
    """
    resp = client.models.generate_content(model=MODEL, contents=prompt)  # ✅ fixed
    data = parse_json(resp.candidates[0].content.parts[0].text)
    data["file"] = file_name
    return data

def pdf_text_from_bytes(data: bytes) -> str:
    """Convert PDF bytes to plain text."""
    with io.BytesIO(data) as bio:
        reader = PdfReader(bio)
        return "".join([p.extract_text() or "" for p in reader.pages])


# --- DB ---
conn = sqlite3.connect("invoices.db")
cur = conn.cursor()
cur.execute(
    """
    CREATE TABLE IF NOT EXISTS invoices (
        file TEXT PRIMARY KEY,
        client TEXT,
        amount REAL,
        product TEXT
    )
    """
)

print(f"🚀 Fetching PDFs from Box folder: {BOX_FOLDER_ID}")

items = box.folder(BOX_FOLDER_ID).get_items(limit=1000)
count = 0

for item in items:
    if item.type == "file" and item.name.lower().endswith(".pdf"):
        print(f"🔎 Box file: {item.name} (id={item.id})")

        # Download file bytes
        data = box.file(item.id).content()
        if not data:
            print(f"⚠️ Skipping {item.name}: empty content")
            continue

        # Extract text & structure
        text = pdf_text_from_bytes(data)
        if not text.strip():
            print(f"⚠️ Skipping {item.name}: no text extracted")
            continue

        extracted = extract_invoice_struct(item.name, text)
        if "error" in extracted:
            print(f"⚠️ Skipping {item.name}: LLM parse error -> {extracted}")
            continue

        # Insert or update DB
        cur.execute(
            """
            INSERT INTO invoices (file, client, amount, product)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(file) DO UPDATE SET
                client=excluded.client,
                amount=excluded.amount,
                product=excluded.product
            """,
            (
                extracted.get("file"),
                extracted.get("client_name"),
                extracted.get("invoice_amount"),
                extracted.get("product_name"),
            ),
        )
        count += 1

conn.commit()

# --- Report ---
print("\n📊 Invoice Report (from Box)")
cur.execute("SELECT COUNT(*), SUM(amount) FROM invoices")
total_invoices, total_amount = cur.fetchone()
print(f"* Total invoices: {total_invoices}")
print(f"* Total amount: ${total_amount}")

print("\n📌 Breakdown by client:")
cur.execute("SELECT client, COUNT(*), SUM(amount) FROM invoices GROUP BY client")
for client_name, c, amt in cur.fetchall():
    print(f"- {client_name}: {c} invoice(s) totaling ${amt}")

conn.close()
print(f"\n✅ Done. Processed/updated {count} file(s) from Box.")

