# ui.py
import streamlit as st
import sqlite3
import pandas as pd
import subprocess
import os
import sys
import io

DB_PATH = "multi_invoices.db"

# ------------------------
# Helpers
# ------------------------
def run_pipeline():
    """Run the invoice pipeline script and capture logs."""
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        script_path = os.path.join(script_dir, "L4_langgraph.py")

        result = subprocess.run(
            [sys.executable, script_path],
            cwd=script_dir,              # ensure we run inside step3_multi_agent
            capture_output=True,
            text=True,
            check=True
        )
        return {"ok": True, "stdout": result.stdout}
    except subprocess.CalledProcessError as e:
        return {"ok": False, "stdout": e.stderr}


def load_invoices():
    """Load invoices table into a DataFrame."""
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH)
    try:
        df = pd.read_sql_query("SELECT * FROM invoices", conn)
    except Exception:
        df = pd.DataFrame()
    conn.close()
    return df


def to_excel_bytes(df: pd.DataFrame):
    """Convert DataFrame to Excel bytes for download."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Invoices")
    return output.getvalue()


# ------------------------
# Streamlit UI
# ------------------------
st.set_page_config(page_title="Invoice AI Dashboard", layout="wide")
st.title("📊 Invoice AI Dashboard")

# --- Run pipeline
st.subheader("Run Invoice Pipeline")
if st.button("Run Pipeline"):
    st.write("Running pipeline, please wait...")
    result = run_pipeline()
    if result["ok"]:
        st.success("Pipeline finished successfully!")
        with st.expander("Show pipeline logs"):
            st.text(result["stdout"])
    else:
        st.error("Pipeline failed.")
        with st.expander("Error details"):
            st.text(result["stdout"])

# --- Load invoices
df = load_invoices()

st.subheader("Invoices Table")
if df.empty:
    st.warning("No invoices found. Run pipeline first.")
else:
    # --- Filters
    col1, col2 = st.columns(2)

    with col1:
        clients = st.multiselect("Filter by client:", options=df["client"].unique())
    with col2:
        products = st.multiselect("Filter by product:", options=df["product"].unique())

    search_term = st.text_input("Search (any field):")

    filtered_df = df.copy()
    if clients:
        filtered_df = filtered_df[filtered_df["client"].isin(clients)]
    if products:
        filtered_df = filtered_df[filtered_df["product"].isin(products)]
    if search_term:
        mask = filtered_df.apply(lambda row: row.astype(str).str.contains(search_term, case=False).any(), axis=1)
        filtered_df = filtered_df[mask]

    # --- Show table
    st.dataframe(filtered_df, width="stretch")

    # --- Downloads
    excel_bytes = to_excel_bytes(filtered_df)
    st.download_button(
        label="Download Excel",
        data=excel_bytes,
        file_name="invoices.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    st.download_button(
        label="Download CSV",
        data=filtered_df.to_csv(index=False).encode("utf-8"),
        file_name="invoices.csv",
        mime="text/csv"
    )

# --- Summary & Analytics
st.subheader("Summary & Analytics")
if not df.empty:
    total_amount = df["amount"].sum()
    total_invoices = len(df)

    st.write(f"**Total invoices:** {total_invoices}")
    st.write(f"**Total amount:** ${total_amount:,.2f}")

    breakdown = df.groupby("client")["amount"].sum().reset_index()
    st.bar_chart(breakdown.set_index("client"))

    # --- AI-style insights
    st.markdown("### 🤖 Insights")
    top_client = df.groupby("client")["amount"].sum().idxmax()
    top_client_val = df.groupby("client")["amount"].sum().max()
    top_product = df.groupby("product")["amount"].sum().idxmax()
    avg_invoice = df["amount"].mean()

    st.write(f"- Your **biggest client** so far: **{top_client}** (${top_client_val:,.2f})")
    st.write(f"- Top **product** by revenue: **{top_product}**")
    st.write(f"- Average invoice size: **${avg_invoice:,.2f}**")
