"""
Step 6: Unit Standardization
Normalizes measurement units using a lookup table. No LLM.
"""
import csv
import logging
from src.utils import CONFIG_DIR

logger = logging.getLogger("medical_pipeline")


class UnitStandardizer:
    def __init__(self):
        self.unit_map = {}
        self.target_units = {}
        self._load_master()
        self._load_ranges()

    def _load_master(self):
        path = CONFIG_DIR / "units_master.csv"
        if not path.exists():
            logger.warning("units_master.csv not found!")
            return
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                raw = row["raw_unit"].strip()
                std = row["standard_unit"].strip()
                self.unit_map[raw] = std
                self.unit_map[raw.lower()] = std
        logger.info(f"Loaded {len(self.unit_map)} unit mappings")

    def _load_ranges(self):
        ranges_path = CONFIG_DIR / "ranges_master.csv"
        if not ranges_path.exists():
            logger.warning("ranges_master.csv not found for unit scaling!")
            return
        with open(ranges_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                test_name = row["test_name"].strip()
                unit = row["unit"].strip()
                self.target_units[test_name] = unit
        logger.info(f"Loaded target units for {len(self.target_units)} tests")

    def standardize(self, unit: str) -> str:
        if not unit or not unit.strip():
            return ""
        unit = unit.strip()
        if unit in self.unit_map:
            return self.unit_map[unit]
        if unit.lower() in self.unit_map:
            return self.unit_map[unit.lower()]
        return unit

    def scale_value(self, test_name: str, raw_val: float, raw_unit: str, target_unit: str) -> float:
        if raw_val is None:
            return None

        # Clean unit strings
        raw_unit_clean = (raw_unit or "").strip().lower()
        target_unit_clean = (target_unit or "").strip().lower()

        # --- Platelet Count (Standard: cells/cumm) ---
        if test_name == "Platelet Count" or target_unit_clean == "cells/cumm":
            # If the raw value is very small (e.g. < 50), it is reported in lakhs (e.g. 3.2 lakhs/cumm)
            if raw_val < 50:
                return round(raw_val * 100000, 2)
            # If the value is between 50 and 1000 (e.g. 150), it's reported in thousands (e.g. 150 thousands/cumm)
            elif raw_val < 1000:
                return round(raw_val * 1000, 2)
            else:
                return raw_val

        # --- WBC Count (Standard: cells/cumm) ---
        elif test_name == "WBC Count":
            # Standard range is around 4,000 to 11,000.
            # If value is very small (< 250) (e.g. 7.2 or 12.5), it is in thousands -> multiply by 1000
            if raw_val < 250:
                return round(raw_val * 1000, 2)
            else:
                return raw_val

        # --- RBC Count (Standard: million/cumm) ---
        elif test_name == "RBC Count":
            # Standard range is around 3.5 to 5.5 million/cumm.
            if raw_val > 1000000:
                return round(raw_val / 1000000, 2)
            elif raw_val > 1000:
                return round(raw_val / 1000, 2)
            else:
                return raw_val

        # --- Hemoglobin or MCHC (Standard: g/dL) ---
        elif test_name in ["Hemoglobin", "MCHC"] or target_unit_clean == "g/dl":
            # Standard range is around 12 to 18 g/dL.
            # If value is in g/L (e.g. 118 or 145), divide by 10
            if raw_val > 40:
                return round(raw_val / 10, 2)
            else:
                return raw_val

        # --- General unit matching fallback ---
        if raw_unit_clean in ["g/l", "gm/l"] and target_unit_clean == "g/dl":
            if raw_val > 40:
                return round(raw_val / 10, 2)

        return raw_val

    def standardize_document(self, doc_record: dict) -> dict:
        if doc_record["classifier"] != "lab_report":
            return doc_record
        for test in doc_record["data"].get("report_details", []):
            raw_unit = test.get("extracted_unit", "") or test.get("unit", "")
            test["standardized_unit"] = self.standardize(raw_unit)

            # Get canonical test name and raw value
            std_test_name = test.get("canonical_test_name")
            raw_val = test.get("numeric_value")

            if std_test_name and raw_val is not None:
                target_unit = self.target_units.get(std_test_name, "")
                # Scale the numeric value
                scaled_val = self.scale_value(std_test_name, raw_val, raw_unit, target_unit)
                test["numeric_value"] = scaled_val

        return doc_record

