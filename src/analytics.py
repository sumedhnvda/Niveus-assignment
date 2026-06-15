"""
Step 11: Analytics Generation
Classifies results against reference ranges: Below/Within/Above Range.
"""
import csv
import logging
from src.utils import CONFIG_DIR

logger = logging.getLogger("medical_pipeline")


class AnalyticsGenerator:
    def __init__(self):
        self.ref_ranges = {}  # test_name -> [(min, max, gender)]
        self._load_reference_ranges()

    def _load_reference_ranges(self):
        path = CONFIG_DIR / "reference_ranges.csv"
        if not path.exists():
            return
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = row["test_name"].strip()
                try:
                    entry = (float(row["normal_min"]), float(row["normal_max"]), row.get("gender", "").strip())
                    self.ref_ranges.setdefault(name, []).append(entry)
                except (ValueError, KeyError):
                    pass

    def classify_result(self, test_name: str, value: float | None, gender: str = None) -> str:
        if value is None:
            return ""
        if test_name not in self.ref_ranges:
            return ""
        entries = self.ref_ranges[test_name]
        # Try gender-specific range first
        mn, mx = None, None
        if gender:
            for e_mn, e_mx, e_gender in entries:
                if e_gender and e_gender.lower() == gender.lower():
                    mn, mx = e_mn, e_mx
                    break
        # Fall back to gender-agnostic range
        if mn is None:
            for e_mn, e_mx, e_gender in entries:
                if not e_gender:
                    mn, mx = e_mn, e_mx
                    break
            if mn is None:
                mn = min(e[0] for e in entries)
                mx = max(e[1] for e in entries)
        if value < mn:
            return "Below Range"
        elif value > mx:
            return "Above Range"
        else:
            return "Within Range"

    def generate_for_document(self, doc_record: dict) -> dict:
        if doc_record["classifier"] != "lab_report":
            return doc_record
        gender = doc_record["data"].get("basic_info", {}).get("gender_standardized")
        for test in doc_record["data"].get("report_details", []):
            canonical = test.get("canonical_test_name", "")
            value = test.get("numeric_value")
            if test.get("validation_flag") == "INVALID_VALUE":
                test["analytics"] = "INVALID"
            else:
                test["analytics"] = self.classify_result(canonical, value, gender)
        return doc_record
