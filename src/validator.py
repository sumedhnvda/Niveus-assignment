"""
Step 9: Validation Engine
Identifies impossible values using physiological range tables.
"""
import csv
import logging
from src.utils import CONFIG_DIR

logger = logging.getLogger("medical_pipeline")


class Validator:
    def __init__(self):
        self.ranges = {}  # test_name -> (absolute_min, absolute_max)
        self._load_ranges()

    def _load_ranges(self):
        path = CONFIG_DIR / "ranges_master.csv"
        if not path.exists():
            logger.warning("ranges_master.csv not found!")
            return
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = row["test_name"].strip()
                try:
                    self.ranges[name] = (float(row["absolute_min"]), float(row["absolute_max"]))
                except (ValueError, KeyError):
                    pass
        logger.info(f"Loaded validation ranges for {len(self.ranges)} tests")

    def validate_value(self, test_name: str, value: float | None) -> str | None:
        """Returns validation flag or None if valid."""
        if value is None:
            return None
        if test_name in self.ranges:
            mn, mx = self.ranges[test_name]
            if value < mn or value > mx:
                return "INVALID_VALUE"
        return None

    def validate_document(self, doc_record: dict) -> dict:
        if doc_record["classifier"] != "lab_report":
            return doc_record
        flagged = 0
        for test in doc_record["data"].get("report_details", []):
            canonical = test.get("canonical_test_name", "")
            value = test.get("numeric_value")
            flag = self.validate_value(canonical, value)
            test["validation_flag"] = flag
            if flag:
                flagged += 1
                logger.debug(f"  Validation flag: {canonical}={value} -> {flag}")
        if flagged:
            logger.info(f"  {flagged} validation flag(s) in {doc_record['source_file']}")
        return doc_record
