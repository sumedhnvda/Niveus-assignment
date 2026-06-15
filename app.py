import os
import sqlite3
import pandas as pd
import streamlit as st
import plotly.express as px
from pathlib import Path
import json

# Setup Paths
PROJECT_ROOT = Path(__file__).parent
OUTPUT_DIR = PROJECT_ROOT / "output"
DB_PATH = OUTPUT_DIR / "standardized_output.db"
INPUT_DIR = PROJECT_ROOT / "input"
LOGS_DIR = PROJECT_ROOT / "logs"

st.set_page_config(page_title="Medical Pipeline Dashboard", layout="wide")

# -------------------------------------------------------------
# Sidebar: Pipeline Controls
# -------------------------------------------------------------
st.sidebar.title("⚙️ Pipeline Controls")

# File Uploader
uploaded_files = st.sidebar.file_uploader("📥 Upload JSONs to Input", type="json", accept_multiple_files=True)
if uploaded_files:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    saved_count = 0
    for f in uploaded_files:
        save_path = INPUT_DIR / f.name
        # Only save if it doesn't exist to prevent constant re-writing on rerun
        if not save_path.exists():
            with open(save_path, "wb") as out:
                out.write(f.getbuffer())
            saved_count += 1
    if saved_count > 0:
        st.sidebar.success(f"Saved {saved_count} new file(s) to input directory.")

# Run Pipeline
if st.sidebar.button("🚀 Run Pipeline"):
    st.sidebar.info("Pipeline is running... Please wait.")
    with st.spinner("Executing Medical Data Pipeline..."):
        try:
            from src.pipeline import run_pipeline
            # Run the pipeline
            run_pipeline(input_dir=INPUT_DIR)
            st.sidebar.success("Pipeline execution complete! Refreshing data...")
            st.cache_data.clear()
            st.rerun()
        except Exception as e:
            st.sidebar.error(f"Pipeline failed: {e}")

# Log Viewer
st.sidebar.markdown("---")
if LOGS_DIR.exists():
    log_files = sorted(LOGS_DIR.glob("*.log"))
    if log_files:
        latest_log = log_files[-1]
        with st.sidebar.expander("📄 View Latest Logs", expanded=False):
            try:
                with open(latest_log, "r") as f:
                    # Read last 100 lines for performance
                    lines = f.readlines()
                    st.code("".join(lines[-100:]), language="text")
            except Exception as e:
                st.error("Could not read logs.")

# Download Center
st.sidebar.markdown("---")
st.sidebar.subheader("📥 Download Exports")

def get_download_button(file_name, label):
    file_path = OUTPUT_DIR / file_name
    if file_path.exists():
        with open(file_path, "rb") as f:
            st.sidebar.download_button(label=label, data=f, file_name=file_name, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

get_download_button("master.xlsx", "Download Master (All)")
get_download_button("lab_reports.xlsx", "Download Lab Reports Only")
get_download_button("discharge_summaries.xlsx", "Download Discharge Summaries Only")


# -------------------------------------------------------------
# Main Dashboard
# -------------------------------------------------------------
st.title("🏥 Medical Pipeline Operational UI")

@st.cache_data(ttl=60)
def load_data():
    if not DB_PATH.exists():
        return pd.DataFrame()
    conn = sqlite3.connect(str(DB_PATH))
    df = pd.read_sql("SELECT * FROM standardized_records", conn)
    conn.close()
    return df

@st.cache_data(ttl=60)
def get_ingestion_stats():
    files_received = 0
    if INPUT_DIR.exists():
        files_received = len(list(INPUT_DIR.glob("*.json")))

    files_processed = 0
    files_failed = 0
    if DB_PATH.exists():
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(DISTINCT document_id) FROM standardized_records")
        res = cursor.fetchone()
        files_processed = res[0] if res else 0
        conn.close()
    
    if LOGS_DIR.exists():
        log_files = sorted(LOGS_DIR.glob("*.log"))
        if log_files:
            latest_log = log_files[-1]
            try:
                with open(latest_log, "r") as f:
                    content = f.read()
                    files_failed = content.count("ERROR")
            except:
                pass

    return files_received, files_processed, files_failed

df = load_data()
files_received, files_processed, files_failed = get_ingestion_stats()

# 1. Pipeline Run Summary
st.header("📊 Pipeline Run Summary (Daily)")
col1, col2, col3, col4 = st.columns(4)

total_records = len(df) if not df.empty else 0
flagged_records = 0

if not df.empty:
    if "test_analytics" in df.columns:
        flagged_records = len(df[df["test_analytics"].isin(["High", "Low", "Critical", "Outlier"])])
    elif "report_details_test_analytics" in df.columns:
        flagged_records = len(df[df["report_details_test_analytics"].isin(["High", "Low", "Critical", "Outlier"])])

col1.metric("Total Files in Input", files_received)
col2.metric("Documents Processed", files_processed)
col3.metric("Errors/Failures (Logs)", files_failed)
col4.metric("Flagged Analytics Results", flagged_records)

if df.empty:
    st.warning("No data found in output database. Please run the pipeline or upload JSONs and run it from the sidebar.")
    st.stop()

# 2. Clinic-level Quality Stats
st.header("🏥 Clinic-level Quality Stats")
clinic_col = "hospital_name" if "hospital_name" in df.columns else "lab_or_hospital_name"

if clinic_col in df.columns and not df[clinic_col].dropna().empty:
    clinic_counts = df[clinic_col].value_counts().reset_index()
    clinic_counts.columns = ['Clinic', 'Record Count']
    
    fig = px.bar(clinic_counts, x='Clinic', y='Record Count', title="Processed Records per Clinic")
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("No clinic data available for charting.")

# 3. Flagged Records Queue
st.header("⚠️ Flagged Records Queue")
analytics_col = "test_analytics" if "test_analytics" in df.columns else "report_details_test_analytics"

if analytics_col in df.columns:
    flagged_df = df[df[analytics_col].isin(["High", "Low", "Critical", "Outlier"])]
    if not flagged_df.empty:
        st.dataframe(flagged_df, use_container_width=True)
    else:
        st.success("No flagged records in the database.")
else:
    st.info("Analytics column missing from the database.")

# 4. Record Inspector
st.header("🔍 Record Inspector")
st.write("View the standardized record rows.")

search_id = st.text_input("Search by Patient Name or Record ID:")

if search_id:
    mask = df["id"].astype(str).str.contains(search_id, case=False, na=False)
    if "patient_name" in df.columns:
        mask = mask | df["patient_name"].astype(str).str.contains(search_id, case=False, na=False)
    search_result = df[mask]
    st.dataframe(search_result, use_container_width=True)
else:
    st.dataframe(df.head(100), use_container_width=True)
