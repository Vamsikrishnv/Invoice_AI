from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import os
import random

# Ensure invoices folder exists
os.makedirs("invoices", exist_ok=True)

# Example clients and products
clients = ["ACME Corp", "Beta Inc", "Delta LLC", "Gamma Solutions", "Omega Tech"]
products = ["AI Subscription", "Cloud Hosting", "Support Plan", "Data Analysis", "Security Package"]

# Generate 5 random invoices
for i in range(1, 6):
    file_path = f"invoices/invoice_{i}.pdf"
    c = canvas.Canvas(file_path, pagesize=letter)

    client = random.choice(clients)
    product = random.choice(products)
    amount = random.randint(1000, 10000)  # random amount between 1k–10k

    c.drawString(100, 750, f"Invoice #{i}")
    c.drawString(100, 720, f"Client: {client}")
    c.drawString(100, 700, f"Amount: {amount}")
    c.drawString(100, 680, f"Product: {product}")
    c.save()


    print(f"✅ Created {file_path} → {client}, {product}, ${amount}")

print("\n🎉 Done! 5 dummy invoices created in 'invoices/'")

    # Overwrite invoice_3.pdf with new values
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

c = canvas.Canvas("invoices/invoice_3.pdf", pagesize=letter)
c.drawString(100, 750, "Invoice #3 - UPDATED")
c.drawString(100, 720, "Client: ACME Corp")
c.drawString(100, 700, "Amount: 9999")
c.drawString(100, 680, "Product: PREMIUM PLAN")
c.save()

print("🔄 Updated invoices/invoice_3.pdf")