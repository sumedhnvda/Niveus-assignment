"""
Step 5: Test Name Standardization
Maps raw test names to canonical names using:
  Tier 1: Clinical_name_standardization.xlsx master dictionary + fuzzy matching
  Tier 2: DeepSeek LLM via OpenRouter (for unknowns)
  Tier 3: BGE-M3 embeddings via Ollama (semantic fallback)
"""

import csv
import logging
from pathlib import Path
from rapidfuzz import fuzz, process
from src.utils import CONFIG_DIR, PROJECT_ROOT

logger = logging.getLogger("medical_pipeline")
FUZZY_THRESHOLD = 80
EMBEDDING_THRESHOLD = 0.75


class TestStandardizer:
    def __init__(self, llm_client=None, embedding_client=None):
        self.llm_client = llm_client
        self.embedding_client = embedding_client
        self.canonical_map = {}      # lowercase synonym -> canonical name
        self.canonical_names = []    # list of canonical names
        self.case_map = {}           # lowercase canonical -> proper case canonical
        self._load_master()

    def _load_master(self):
        """Load canonical test names from Clinical_name_standardization.xlsx (primary source)."""
        xlsx_path = PROJECT_ROOT / "Clinical_name_standardization.xlsx"
        if not xlsx_path.exists():
            logger.warning("Clinical_name_standardization.xlsx not found! Test standardization will be limited.")
            return

        try:
            import openpyxl
            wb = openpyxl.load_workbook(xlsx_path, read_only=True)
            ws = wb.active

            rows = list(ws.iter_rows(min_row=2, values_only=True))  # skip header
            for row in rows:
                if not row or not row[0]:
                    continue
                canonical = str(row[0]).strip()
                # row[2] contains original test names as string like "[HAEMOGLOBIN,Haemoglobin,Hb,haemoglobin]"
                variations_str = str(row[2]).strip() if row[2] else ""

                self.canonical_names.append(canonical)
                self.canonical_map[canonical.lower()] = canonical
                self.case_map[canonical.lower()] = canonical

                # Parse variations from the bracketed list
                if variations_str.startswith("[") and variations_str.endswith("]"):
                    variations_str = variations_str[1:-1]
                for syn in variations_str.split(","):
                    syn = syn.strip().lower()
                    if syn:
                        self.canonical_map[syn] = canonical

            wb.close()
            logger.info(f"Loaded {len(self.canonical_names)} canonical test names from xlsx")

        except Exception as e:
            logger.error(f"Failed to load Clinical_name_standardization.xlsx: {e}")

        # Also load reference_ranges.csv to add those test names as known canonicals
        ref_path = CONFIG_DIR / "reference_ranges.csv"
        if ref_path.exists():
            with open(ref_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    name = row["test_name"].strip()
                    lower = name.lower()
                    if lower not in self.canonical_map:
                        self.canonical_names.append(name)
                        self.canonical_map[lower] = name
                        self.case_map[lower] = name

    def standardize(self, test_name: str) -> tuple[str, str, float]:
        """Returns (canonical_name, method, confidence)."""
        if not test_name or not test_name.strip():
            return test_name, "empty", 0.0
        clean = test_name.strip()
        lower = clean.lower()
        if lower in ("test_name", "comment", "ote", "negative", "absent"):
            return clean, "skip", 0.0
        canonical, method, confidence = self._standardize_raw(clean)
        canonical_lower = canonical.lower()
        if canonical_lower in self.case_map:
            canonical = self.case_map[canonical_lower]
        return canonical, method, confidence

    def _standardize_raw(self, clean: str) -> tuple[str, str, float]:
        lower = clean.lower()
        # Tier 1a: Exact match
        if lower in self.canonical_map:
            return self.canonical_map[lower], "exact", 1.0

        # Tier 1b: Fuzzy match
        match = process.extractOne(lower, list(self.canonical_map.keys()), scorer=fuzz.WRatio)
        if match and match[1] >= FUZZY_THRESHOLD:
            canonical = self.canonical_map[match[0]]
            self.canonical_map[lower] = canonical
            return canonical, "fuzzy", round(match[1] / 100, 2)

        # Tier 2: Embedding similarity
        if self.embedding_client and self.embedding_client.is_available:
            best, score = self.embedding_client.find_most_similar(clean, self.canonical_names, EMBEDDING_THRESHOLD)
            if best:
                self.canonical_map[lower] = best
                return best, "embedding", round(score, 2)

        return clean, "unknown", 0.0

    def standardize_document(self, doc_record: dict) -> dict:
        """Standardize all test names in a lab report document."""
        if doc_record["classifier"] != "lab_report":
            return doc_record
        report_details = doc_record["data"].get("report_details", [])

        if self.llm_client:
            # Prepare standard tests list from reference_ranges.csv for alignment
            standard_tests = []
            ref_path = CONFIG_DIR / "reference_ranges.csv"
            if ref_path.exists():
                with open(ref_path, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        standard_tests.append({
                            "test_name": row["test_name"].strip(),
                            "min": row["normal_min"].strip(),
                            "max": row["normal_max"].strip(),
                            "unit": row["unit"].strip()
                        })

            # 1. Align using LLM (catches OCR shifts)
            llm_alignments = self.llm_client.align_shifted_tests(report_details, standard_tests)

            # 2. Batch LLM fallback for spelling mistakes/truncations not aligned
            unknown_tests = []
            for test in report_details:
                raw_name = test.get("test_name", "")
                raw_name_strip = raw_name.strip()
                if raw_name_strip in llm_alignments:
                    continue
                # See if local rules can map it
                canonical, method, _ = self.standardize(raw_name)
                if method == "unknown":
                    unknown_tests.append(raw_name_strip)

            if unknown_tests:
                unknown_tests = list(set(unknown_tests))
                try:
                    mappings = self.llm_client.standardize_test_names(unknown_tests)
                    for k, v in mappings.items():
                        self.canonical_map[k.lower()] = v
                except Exception as e:
                    logger.warning(f"Batch LLM test mapping failed: {e}")

            # 3. Final Assignment
            for test in report_details:
                raw_name = test.get("test_name", "")
                raw_name_strip = raw_name.strip()
                
                if raw_name_strip in llm_alignments:
                    canonical = llm_alignments[raw_name_strip]
                    method = "llm_alignment"
                    confidence = 0.85
                else:
                    canonical, method, confidence = self.standardize(raw_name)
                    if method == "unknown":
                        canonical = raw_name_strip # Fallback to original
                        
                canonical_lower = canonical.lower()
                if canonical_lower in self.case_map:
                    canonical = self.case_map[canonical_lower]

                test["canonical_test_name"] = canonical
                test["standardization_method"] = method
                test["standardization_confidence"] = confidence
        else:
            # No LLM available — use local matching only
            for test in report_details:
                raw_name = test.get("test_name", "")
                canonical, method, confidence = self.standardize(raw_name)
                
                canonical_lower = canonical.lower()
                if canonical_lower in self.case_map:
                    canonical = self.case_map[canonical_lower]
                    
                test["canonical_test_name"] = canonical
                test["standardization_method"] = method
                test["standardization_confidence"] = confidence

        return doc_record
