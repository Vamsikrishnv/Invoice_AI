# 🧾 Invoice AI — LangGraph + Streamlit Prototype

I built this project to understand how AI can automate real business workflows — not just generate text.  
The goal was simple: take a folder of invoices, read them, extract client and amount details, store them in a database, and show everything in a clean dashboard.  

This is the **first working prototype** of that idea.  
It connects LangGraph (for multi-agent logic), Gemini AI (for extraction), Box (for storage), and Streamlit (for dashboard visualization).  

---

## 🧠 What It Does

- Reads PDF invoices from a Box folder  
- Extracts structured data using **Gemini AI (2.5 Flash)**  
- Validates and writes that data into an **SQLite database**  
- Displays everything in a **Streamlit dashboard**  
- Lets you run the pipeline, view tables, filter results, and export Excel files  
- Fully modular — you can swap Gemini → OpenAI or Box → Local folder anytime  

---

## ⚙️ Tech Stack

| Layer | Technology |
|-------|-------------|
| Workflow Logic | **LangGraph** |
| LLM Parsing | **Gemini 2.5 Flash** |
| File Storage | **Box SDK (Developer API)** |
| Database | **SQLite 3** |
| Frontend | **Streamlit** |
| PDF Reader | **PyPDF2** |

---

## 🧩 Architecture Flow

+------------------+ +-------------------+ +-----------------+ +----------------+
| Box Folder | --> | LangGraph Flow | --> | SQLite DB | --> | Streamlit UI |
| (PDF Invoices) | | (Read → Parse → | | (multi_invoices)| | (Filters, |
| | | Validate → Write) | | | | Charts, Export)|
+------------------+ +-------------------+ +-----------------+ +----------------+

yaml
Copy code

Each step is modular.  
You can replace Box with local uploads, Gemini with OpenAI, or SQLite with PostgreSQL — the system design stays the same.

---

## 🔧 Setup Instructions

### 1. Clone the project
```bash
git clone https://github.com/<your-username>/invoice-ai.git
cd invoice-ai/step3_multi_agent
2. Create a virtual environment
bash
Copy code
python -m venv venv
venv\Scripts\activate          # on Windows
# or
source venv/bin/activate       # on macOS/Linux
3. Install dependencies
bash
Copy code
pip install -r requirements.txt
If you don’t have a requirements.txt, create one:

bash
Copy code
langgraph
streamlit
PyPDF2
python-dotenv
boxsdk
google-genai
pandas
openpyxl
4. Add environment variables
Create a .env file in the root directory:

bash
Copy code
GEMINI_API_KEY=your_gemini_api_key_here
BOX_DEVELOPER_TOKEN=your_box_dev_token_here
BOX_FOLDER_ID=your_box_folder_id_here
Where to get these:
Gemini API Key:
https://aistudio.google.com/app/apikey

Box Developer Token:
Go to https://app.box.com/developers/console
→ Create a new “Custom App”
→ Choose “OAuth2 with Developer Token”
→ Copy the Developer Token and your Folder ID (from folder URL like https://app.box.com/folder/123456789 → BOX_FOLDER_ID=123456789)

🧱 Run the Backend (LangGraph Pipeline)
bash
Copy code
python L4_langgraph.py
If everything is configured correctly, you’ll see:

css
Copy code
>>> Running invoice pipeline...
[db upsert] invoice_1.pdf -> Delta LLC, 5152.0, AI Subscription
[pipeline ok]
Summary: Database has 6 invoices worth $39,387.0
That means:

✅ PDFs read successfully

✅ Data extracted by Gemini

✅ Stored into SQLite (multi_invoices.db)

✅ Ready for the dashboard

💻 Run the Streamlit Dashboard
bash
Copy code
streamlit run ui.py
You’ll get two URLs:

cpp
Copy code
Local:    http://localhost:8501
Network:  http://<your-ip>:8501
Open it in your browser → you’ll see:

“Run Pipeline” button (triggers LangGraph)

Invoice Table with filters

Total summary & bar chart by client

Export filtered results as Excel

📂 Folder Structure
bash
Copy code
invoice_ai/
│
├── step3_multi_agent/
│   ├── L4_langgraph.py       # LangGraph pipeline (backend)
│   ├── ui.py                 # Streamlit dashboard (frontend)
│   ├── multi_invoices.db     # SQLite database
│
├── .env                      # API keys
├── requirements.txt
└── README.md
⚡ Optional Improvements
Add a drag-and-drop upload in Streamlit → auto-send to Box

Replace SQLite with PostgreSQL for scaling

Deploy the dashboard on Streamlit Cloud or Render

Wrap Box + DB access as an MCP Server for modular orchestration

Switch to OpenAI GPT-4o or Anthropic Claude for extraction

🧩 Example Output
pgsql
Copy code
[db upsert] invoice_1.pdf -> Delta LLC, 5152.0, AI Subscription
[db upsert] invoice_2.pdf -> Beta Inc, 9792.0, Support Plan
[pipeline ok]
Summary: Database has 6 invoices worth $39,387.0
Analytics: Top Client = ACME Corp ($14,999)
🧠 What I Learned Building This
How to use LangGraph for chaining multi-agent tasks

How to extract structured JSON from unstructured PDF text

How to connect external APIs (Box, Gemini) to local systems

How to build real dashboards to visualize LLM outputs

Most importantly, how to think like a product engineer — not just a coder

🧭 Next Steps
Add MCP servers for modular access (Box, DB, AI)

Add alert system for large or overdue invoices

Improve prompt accuracy for multilingual documents

Integrate user login + permissions for real teams

🤝 Contribute
This is still an early prototype.
If you want to extend it (for example, local uploads, AWS S3, or PostgreSQL), fork it and tag me — I’d love to see what you build.

👤 Author
Vamshi Krishna Thipparaveni
Full Stack + GenAI Engineer
Building intelligent systems that automate boring work.



This project started as a small experiment.
It turned into a blueprint for how AI + Automation can run real business workflows — cleanly, modularly, and fast.
