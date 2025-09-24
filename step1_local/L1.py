import os, json, sqlite3, re

print("🚀 Starting invoice processor...")

from dotenv import load_dotenv
from google import genai
from PyPDF2 import PdfReader

# Load API key
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
print("🔑 GEMINI_API_KEY loaded:", api_key if api_key else "❌ Not Found")

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = "gemini-2.5-flash"


def parse_json(content):
    try:
        return json.loads(content)
    except:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match: return json.loads(match.group())
    return {"error": "invalid response"}

def extract_invoice(file, text):
    prompt = f"""
    Extract:
    - client_name (string)
    - invoice_amount (float)
    - product_name (string)
    Return as JSON. Text: {text}
    """
    response = client.models.generate_content(model=MODEL, contents=prompt)
    result = parse_json(response.candidates[0].content.parts[0].text)
    result["file"] = file
    return result

# DB setup
conn = sqlite3.connect("invoices.db")
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS invoices (
    file TEXT PRIMARY KEY,
    client TEXT,
    amount REAL,
    product TEXT
)
""")

# Process PDFs
for file in os.listdir("invoices"):
    if file.endswith(".pdf"):
        text = "".join([p.extract_text() or "" for p in PdfReader(f"invoices/{file}").pages])
        data = extract_invoice(file, text)
        cursor.execute("""
        INSERT INTO invoices (file, client, amount, product)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(file) DO UPDATE SET
            client=excluded.client, amount=excluded.amount, product=excluded.product
        """, (data["file"], data["client_name"], data["invoice_amount"], data["product_name"]))

conn.commit()

# Report
print("\n📊 Invoice Report")

cursor = conn.cursor()
cursor.execute("SELECT COUNT(*), SUM(amount) FROM invoices")
total_invoices, total_amount = cursor.fetchone()

print(f"* Total invoices: {total_invoices}")
print(f"* Total amount: ${total_amount}")

print("\n📌 Breakdown by client:")
cursor.execute("SELECT client, COUNT(*), SUM(amount) FROM invoices GROUP BY client")
for client, count, amount in cursor.fetchall():
    print(f"- {client}: {count} invoice(s) totaling ${amount}")

conn.close()
