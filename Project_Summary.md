# 🏥 Medical Data Standardization Pipeline

> [!NOTE]  
> **Project Goal**: To engineer a robust, production-grade pipeline that ingests messy, non-standardized medical JSON data (Lab Reports & Discharge Summaries) from OCR output, normalizes it using deterministic rules and LLM intelligence, and exports it into clean, canonical BigQuery-ready database schemas and Excel files.

---

## 🏗️ Architecture Overview

The pipeline operates in a series of highly decoupled, modular steps. It leverages a hybrid approach: **deterministic rules** (for high speed and accuracy) combined with **AI models** (for ambiguity resolution and semantic matching).

```mermaid
graph TD
    A[Raw JSON Input] --> B(Ingestion & Classification)
    B --> C{Document Type}
    
    C -->|Lab Report| D(Test Extraction & Range Parsing)
    D --> E[Test Name Standardization]
    E --> F[Unit & Analytics Generation]
    
    C -->|Discharge Summary| G(Demographics Normalization)
    G --> H[Medicine & Frequency Standardization]
    
    F --> I{Deduplication & Validation}
    H --> I
    
    I --> J(Schema Flattening)
    J --> K[(SQLite / Excel Export)]
```

---

## 🔑 Key Engineering Transformations

To make this pipeline professional-grade, several major overhauls were implemented:

### 1. 🚀 Engine Upgrade: DeepSeek via OpenRouter
Initially, the pipeline relied on a mix of Groq and local Ollama (`gemma4:12b`), which suffered from rate limits, high latency, and hanging during large batch generation.
- **Solution**: We migrated the generative intelligence to **DeepSeek v4 Flash** via OpenRouter.
- **Result**: Massive speed improvements (processing complex JSON files in under 2.5 minutes) and highly reliable JSON-only responses, eliminating parsing failures.

### 2. 🗄️ "Long Format" Ideal Schema Alignment
The initial pipeline produced a "wide" data format (one column per test). This is an anti-pattern for modern data warehouses like BigQuery.
- **Solution**: We completely rewrote the `SchemaManager` to flatten the data into a **Long Format**.
  - **Lab Reports**: Output *one row per test result*.
  - **Discharge Summaries**: Output *one row per medication*.
- **Result**: A unified 79-column structure (`standardized_records`) that perfectly matches the downstream analytics requirements.

### 3. ⏱️ Machine-Learning Ready Frequencies
Medical medication frequencies were highly varied, with Latin abbreviations ("TDS", "BID") and raw strings ("12 HOURLY", "1-0-1"). 
- **Solution**: Added a regex-powered `standardize_frequency` function that intelligently maps all formats into a strict hourly interval structure.
- **Result**: "TDS", "1-1-1", and "8 HOURLY" all become `"8hrs"`. "BD" and "12 HOURLY" become `"12hrs"`. This provides continuous, clean numerical intervals for downstream ML training.

### 4. 📅 Configurable Date Standardizer
Different hospital networks have distinct requirements for their analytics date formats.
- **Solution**: Demographics parsing now looks at `.env` for `OUTPUT_DATE_FORMAT`. 
- **Result**: By changing one variable (e.g., `%Y-%m-%d` or `%d/%m/%Y`), the pipeline will instantly adapt and rewrite every extracted admission, discharge, and bill date to the desired format.

### 5. 🧠 Smart Test Name Resolution
Clinical test names are notoriously messy (e.g., "aemoglobin" due to OCR errors).
- **Solution**: Implemented a 3-Tier standardizer:
  1. **Tier 1 (Rules)**: Loads `Clinical_name_standardization.xlsx` to resolve known British/American variants. Uses Fuzzy String Matching (`rapidfuzz`).
  2. **Tier 2 (Semantic)**: Uses local **BGE-M3 Embeddings** (via Ollama) to find conceptually similar test names.
  3. **Tier 3 (LLM)**: Asks DeepSeek to align misaligned or heavily corrupted OCR strings based on reference ranges and units.

---

## ⚙️ The Pipeline Steps (End-to-End)

| Step | Component | Description |
| :--- | :--- | :--- |
| **1** | `Ingestion` | Reads raw JSON files from the upstream OCR system. |
| **2** | `Classifier` | Identifies if a document is a `lab_report` or `discharge_summary`. Uses DeepSeek for ambiguous documents. Normalizes wildly varying JSON keys. |
| **3** | `Demographics` | Cleans patient data. Normalizes genders and formats dates using the `OUTPUT_DATE_FORMAT` setting. |
| **4** | `Test Extractor` | (Labs) Parses strings like `"13-17"` into `range_low` (13.0) and `range_high` (17.0). |
| **5** | `Test Standardizer`| (Labs) Maps messy test names to canonical IDs using the 3-Tier strategy described above. |
| **6** | `Unit Standardizer`| (Labs) Normalizes units (e.g., `g/l` -> `g/dL`) and automatically scales the numeric values to match the new unit. |
| **7** | `Med Standardizer` | (Discharge) Maps branded Indian medicines to generic INN names, intelligently maps dosages to `Xhrs` intervals, and natively extracts `medicine_type` (e.g., `TAB`, `INJ`, `CAP`, `POWDER`) from messy OCR names. |
| **8** | `Deduplicator` | Removes exact duplicate documents and flags semantic duplicates using vector embeddings. |
| **9** | `Validator` | Flags biologically impossible values based on absolute minimum/maximum bounds. |
| **10** | `Analytics` | Classifies lab results as **Low**, **Normal**, or **High** by comparing them against gender-specific reference ranges. |
| **11** | `Exporter` | Flattens the hierarchical JSON and writes to output databases. |

---

## 📊 Outputs Generated

The exporter has been heavily modified to be highly organized and idempotent. Dropping a file in the folder and running the script will safely wipe and rewrite the clean data without duplicating rows.

> [!TIP]  
> **Output Formats Created:**  
> 1. 🗄️ **`standardized_output.db`**: A SQLite database containing a single unified `standardized_records` table (perfect for querying).
> 2. 📄 **`master.xlsx`**: An Excel file containing the fully merged dataset (all documents, all 79 columns).
> 3. 📄 **`lab_reports.xlsx`**: A pre-filtered Excel sheet containing strictly laboratory records.
> 4. 📄 **`discharge_summaries.xlsx`**: A pre-filtered Excel sheet containing strictly medication and discharge details.

---

## 💡 Design Philosophy & Assumptions

### How It Was Built & Thought Process
The overarching design philosophy for this pipeline was to balance **deterministic accuracy** with **generative flexibility**, all while keeping operational costs radically low. 
- **Deterministic First**: Rules, regex, and static mappings (e.g., `Clinical_name_standardization.xlsx`) process the bulk of the structured data at zero cost and near-zero latency.
- **Semantic Second**: Local text embeddings (`BGE-M3` via Ollama) act as an intelligent fallback for near-matches, handling typos and variations seamlessly.
- **Generative Last**: The LLM (`deepseek-v4-flash` via OpenRouter) is invoked only as a final tier for heavily corrupted OCR strings or structural realignment, minimizing token consumption.

### Architectural Decisions & Cost Efficiency
- **Persistent Local Caching (`.llm_cache.json`)**: To prevent identical unknown tests or medicines from triggering redundant API calls across multiple runs, we implemented a persistent local JSON cache. Once the LLM successfully maps an item, it is permanently saved. Subsequent runs instantly fetch the result from disk at 0 latency and 0 cost, effectively making the pipeline "learn" over time.
- **Hyper-Cheap Inference (~10 paisa / JSON)**: By aggressively routing standard inputs through local Python rules, batching unknown items into a single LLM request, and caching all results, the pipeline achieves astounding cost-efficiency. Testing shows an average LLM cost of just **1 INR per 10 JSONs** (~10 paisa per file).
- **Local Over Cloud**: Due to the lack of pre-provisioned cloud credits (GCP), I consciously built this as a **100% local, deploy-anywhere project**. It simulates cloud ingestion by monitoring local folders, utilizes local embeddings (Ollama) to avoid OpenAI API costs, and exports to a local SQLite database rather than requiring a managed BigQuery instance. This ensures the pipeline can be evaluated, run, and proven on any machine instantly.
- **Focusing on the Concrete**: I strictly avoided adding non-implemented boilerplate for theoretical cloud services. Instead, the focus was placed purely on building an exceptionally robust local standardizer, deduplicator, and Streamlit operational dashboard that actually works out-of-the-box.

---

## ✅ Requirements Mapping (How It Was Done)

This section maps out exactly how every single "Required" feature was achieved cleanly in the local environment:

### FR-1: Data Ingestion & Duplicates
- **FR-1.1 Multi-source Ingestion**: `src/ingestion.py` monitors the local `input/` folder (simulating GCS) and handles JSON discovery and validation robustly.
- **FR-1.2 Duplicate Detection**: `src/deduplicator.py` implements a 2-tier check: Exact ID matching and BGE-M3 Semantic Embedding Fingerprints (flagging duplicates with >95% similarity).
- **FR-1.3 Schema Flexibility**: Built inherently into all parsers (`src/classifier.py` and `src/schema_manager.py`) using safe `.get()` fallbacks and LLM-driven generic extraction mappings.

### FR-2: Data Standardisation
- **FR-2.1 Test Name Normalisation**: `src/test_standardizer.py` implements a 3-tier fallback (Exact/Fuzzy Rule Matching via the `.xlsx` → BGE-M3 Embeddings → DeepSeek Contextual Alignment).
- **FR-2.2 Fixed Column Schema**: `src/schema_manager.py` enforces a rigid 78-column "Long Format" mirroring the exact ideal output schema provided, regardless of input shape.
- **FR-2.3 Numeric Conversion**: Handled in `src/test_extractor.py`, natively separating complex string results like `13-17` into distinct `range_low` and `range_high` float columns.
- **FR-2.4 Unit Harmonisation**: `src/unit_standardizer.py` actively standardizes formats and mathematically scales extracted values to match canonical target units.

### FR-3: Validation & Analytics
- **FR-3.1 Range Validation**: `src/validator.py` evaluates all numeric extractions against established min/max bounds and correctly flags results in the analytics column.
- **FR-3.2 Outlier Detection**: `src/outlier_detector.py` scans for biologically impossible numbers (e.g., haemoglobin levels of 999) and distinctively tags them as outliers.

### FR-4 & FR-5: Output & UI
- **FR-4.1 Structured DB Load**: `src/exporter.py` enforces idempotency (DROP TABLE/REPLACE mechanics) and outputs a robust `standardized_output.db` SQLite file mapping cleanly to standard DWH requirements.
- **FR-5.1 Interactive Pipeline Dashboard**: A fully functional `app.py` Streamlit UI exposes operational KPI metrics, charts clinic-level ingestion, isolates flagged/failed records, and hosts a search-enabled record inspector. **New Feature**: Users can now directly upload JSON files via the UI, execute the pipeline backend via a simple button, view the streaming logs, and selectively download `master`, `lab_report`, or `discharge_summary` Excel files right from the browser.

### Key NFRs Addressed
- **Zero-code Onboarding (NFR-2.1)**: Adding tests or clinics only requires editing the mapping `.xlsx` or `config/` files.
- **Fault Tolerance (NFR-3.1)**: Widespread `try/except` safeguards prevent malformed documents from halting the batch run.
- **Data Lineage (NFR-4.2)**: Every flattened database row maps back to its source JSON `file_gcs_path`, `trace_id`, and `ingestion_timestamp`.
