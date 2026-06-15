"""
Step 10: Outlier Detection
Flags extreme but possible values using rule-based thresholds.
"""
import csv
import logging
from src.utils import CONFIG_DIR

logger = logging.getLogger("medical_pipeline")


class OutlierDetector:
    def __init__(self):
        self.ref_ranges = {}  # test_name -> (normal_min, normal_max)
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
                    mn = float(row["normal_min"])
                    mx = float(row["normal_max"])
                    # Use gender-agnostic widest range
                    if name in self.ref_ranges:
                        existing = self.ref_ranges[name]
                        self.ref_ranges[name] = (min(existing[0], mn), max(existing[1], mx))
                    else:
                        self.ref_ranges[name] = (mn, mx)
                except (ValueError, KeyError):
                    pass

    def detect_outlier(self, test_name: str, value: float | None) -> str | None:
        if value is None or test_name not in self.ref_ranges:
            return None
        mn, mx = self.ref_ranges[test_name]
        range_width = mx - mn
        if range_width <= 0:
            return None
        # Extreme outlier: more than 3x the range width away from boundaries
        if value < mn - 3 * range_width or value > mx + 3 * range_width:
            return "EXTREME_OUTLIER"
        # Moderate outlier: more than 2x the range width away
        if value < mn - 2 * range_width or value > mx + 2 * range_width:
            return "MODERATE_OUTLIER"
        return None

    def detect_in_document(self, doc_record: dict) -> dict:
        if doc_record["classifier"] != "lab_report":
            return doc_record
        for test in doc_record["data"].get("report_details", []):
            canonical = test.get("canonical_test_name", "")
            value = test.get("numeric_value")
            # Skip if already flagged as invalid
            if test.get("validation_flag") == "INVALID_VALUE":
                test["outlier_flag"] = None
                continue
            test["outlier_flag"] = self.detect_outlier(canonical, value)
        return doc_record
