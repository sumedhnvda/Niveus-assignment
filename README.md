# 🏥 Medical Data Standardization Pipeline

A hyper-efficient, hybrid deterministic and generative pipeline for standardizing messy, non-standardized medical JSON data (Lab Reports & Discharge Summaries) into clean, BigQuery-ready database schemas and Excel files.

## 🚀 Quick Start Guide

### 1. Set Up Your Environment
Ensure you have Python 3.9+ installed.
```bash
# Create and activate a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy the example environment file and add your OpenRouter API key.
```bash
cp .env.example .env
```
Open `.env` and add your OpenRouter key (`OPENROUTER_API_KEY=your_key_here`). This powers the DeepSeek v4 Flash extraction engine.

### 3. Start Local Embeddings (Ollama)
This project relies on local embeddings to keep costs near zero and ensure privacy for semantic matching.
1. Install [Ollama](https://ollama.com/).
2. Pull the required embedding model (this only needs to be run once):
```bash
ollama pull bge-m3
```

### 4. Two Ways to Run the Pipeline

**Option A: Via the Terminal (CLI)**
Place your raw medical JSON files into the `input/` directory, then execute:
```bash
python run.py
```
*The pipeline will process the files and dump the standardized data into the `output/` directory (as `standardized_output.db` and Excel files).*

**Option B: Via the Interactive Dashboard (UI)**
Run the Streamlit app to access the web UI:
```bash
streamlit run app.py
```
From the dashboard's left sidebar, you can:
1. Directly drag-and-drop `.json` files to upload them.
2. Click **"🚀 Run Pipeline"** to execute the pipeline directly from your browser.
3. View the live execution logs directly within the UI.
4. Download the resulting `master.xlsx`, `lab_reports.xlsx`, and `discharge_summaries.xlsx` files.

---

## 🏗️ Architecture Summary

The pipeline operates in 11 highly decoupled, modular steps located in `src/`.
1. **Ingestion & Classification**: Discovers JSONs, validates structures, and classifies documents as `lab_report` or `discharge_summary`.
2. **Extraction & Demographics**: Normalizes dates (configurable via `.env`) and splits raw numeric ranges (e.g. `"13-17"`) into float columns.
3. **Multi-Tier Standardization**: 
   - *Test Names*: Aligned using `Clinical_name_standardization.xlsx` rules, fuzzy matching, local embeddings, and finally LLM.
   - *Medicines*: Standardizes brand names to generics and intelligently converts varied string dosages ("TDS", "BID") into clean intervals ("8hrs", "12hrs").
4. **Validation & Deduplication**: Checks numbers against medical reference ranges, flags biological outliers, and utilizes semantic fingerprints to drop duplicate documents.
5. **Schema Flattening & Export**: Converts the nested JSON extractions into a strict 78-column "Long Format" (`schema_manager.py`) and idempotently exports to SQLite and `.xlsx`.

*(For a deeper dive, read `Project_Summary.md`)*

---

## 💡 Key Design Decisions

1. **Deterministic First, Generative Last**: We heavily rely on rules, regex, and static mappings (`.xlsx`) to process the bulk of data instantly at zero cost. The LLM (`deepseek-v4-flash`) is only invoked as a final tier for heavily corrupted OCR text or complex realignment.
2. **Hyper-Cheap Inference**: By minimizing LLM token consumption, inference costs drop to an incredible **~10 paisa per JSON** (1 INR per 10 JSONs).
3. **Local Over Cloud**: Built as a 100% local, deploy-anywhere project. It simulates cloud ingestion via local folders, uses local SQLite instead of BigQuery, and utilizes Ollama for local BGE-M3 embeddings, requiring absolutely no pre-provisioned cloud credits to evaluate or run.
4. **Zero-Code Onboarding**: Adding new clinics or handling new test variants requires zero code changes—you simply update the `.xlsx` or `.csv` mapping dictionaries.

---

## ⚠️ Known Limitations

1. **Ollama Dependency**: The semantic deduplication and Tier-2 test name matching strictly require the Ollama daemon to be running locally with the `bge-m3` model. If Ollama is offline, the pipeline will gracefully fall back to exact/fuzzy string matching, reducing standardization coverage slightly.
2. **API Rate Limits**: While DeepSeek v4 Flash is exceptionally fast and cheap via OpenRouter, massive concurrent batch processing (e.g., thousands of files simultaneously) may hit API rate limits if the `.env` key is on a free/basic tier.
3. **Local File System**: `app.py` and `ingestion.py` are currently hardcoded to read from the local `input/` and `output/` directories. Moving to a true cloud production environment would require swapping these `pathlib` calls with `google-cloud-storage` or `boto3` clients.
