"""
Step 7: Medicine Standardization
Maps brand names to generic (INN) names using master CSV + LLM.
"""
import csv
import logging
from rapidfuzz import fuzz, process
from src.utils import CONFIG_DIR

logger = logging.getLogger("medical_pipeline")
FUZZY_THRESHOLD = 85


class MedicineStandardizer:
    def __init__(self, llm_client=None):
        self.llm_client = llm_client
        self.brand_to_generic = {}
        self._load_master()

    def _load_master(self):
        path = CONFIG_DIR / "medicine_master.csv"
        if not path.exists():
            logger.warning("medicine_master.csv not found!")
            return
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                brand = row["brand_name"].strip()
                generic = row["generic_name"].strip()
                self.brand_to_generic[brand.lower()] = generic
        logger.info(f"Loaded {len(self.brand_to_generic)} medicine mappings")

    def standardize(self, medicine_name: str) -> tuple[str, str]:
        """Returns (generic_name, method)."""
        if not medicine_name or not medicine_name.strip():
            return medicine_name, "empty"
        clean = medicine_name.strip()
        lower = clean.lower()
        if lower in ("n/a", "na", "nil", "none", ""):
            return "", "skip"

        # Exact match
        if lower in self.brand_to_generic:
            val = self.brand_to_generic[lower]
            if isinstance(val, dict):
                return val.get("generic_name", clean), "exact"
            return val, "exact"

        # Fuzzy match
        match = process.extractOne(lower, list(self.brand_to_generic.keys()), scorer=fuzz.WRatio)
        if match and match[1] >= FUZZY_THRESHOLD:
            val = self.brand_to_generic[match[0]]
            if isinstance(val, dict):
                generic = val.get("generic_name", clean)
            else:
                generic = val
            self.brand_to_generic[lower] = generic
            return generic, "fuzzy"

        return clean, "unknown"

    def standardize_frequency(self, freq: str) -> str:
        """Convert medical frequency abbreviations into explicit time formats."""
        if not freq:
            return ""
        
        f = freq.strip().upper()
        
        # Common abbreviation mappings mapped to hour intervals
        mapping = {
            "OD": "24hrs",
            "BD": "12hrs",
            "BID": "12hrs",
            "TDS": "8hrs",
            "TID": "8hrs",
            "QID": "6hrs",
            "SOS": "As needed",
            "HS": "At bedtime",
            "PRN": "As needed",
            "Q4H": "4hrs",
            "Q6H": "6hrs",
            "Q8H": "8hrs",
            "Q12H": "12hrs",
            "STAT": "Immediately",
            "1-0-0": "24hrs",
            "0-0-1": "24hrs",
            "1-0-1": "12hrs",
            "1-1-1": "8hrs",
            "1-1-1-1": "6hrs"
        }
        
        # If exact match exists
        if f in mapping:
            return mapping[f]
            
        import re
        
        # Convert explicit "X HOURLY" or "X HOURS" or "EVERY X HOURS" to "Xhrs"
        match_hours = re.search(r"(?:EVERY\s+)?(\d+(?:\.\d+)?)\s*HOUR(?:LY|S)?", f, re.IGNORECASE)
        if match_hours:
            return f"{match_hours.group(1)}hrs"

        # Convert "X DAYS" or "X DAY" to hours (X * 24hrs)
        match_days = re.search(r"(?:EVERY\s+)?(\d+(?:\.\d+)?)\s*DAY(?:S)?", f, re.IGNORECASE)
        if match_days:
            val = float(match_days.group(1)) * 24
            val_str = int(val) if val.is_integer() else val
            return f"{val_str}hrs"

        # Try to find abbreviation anywhere in the string and just return the interval
        for abbr, full in mapping.items():
            if re.search(rf"\b{abbr}\b", f):
                return full
            
        return f.strip()

    def standardize_document(self, doc_record: dict) -> dict:
        """Standardize medicine names and frequencies in discharge summaries."""
        if doc_record["classifier"] != "discharge_summary":
            return doc_record
        data = doc_record["data"]

        # PRE-BATCH LLM LOOKUPS
        raw_meds_to_standardize = []
        for med in data.get("dischargeMedications", []):
            raw_meds_to_standardize.append(med.get("medicine", ""))
            
        for raw in data.get("medicineInjectionsInvestigation", []):
            if isinstance(raw, str):
                raw_meds_to_standardize.append(raw)
            elif isinstance(raw, dict):
                raw_meds_to_standardize.append(raw.get("medicine", raw.get("raw", "")))
                
        if self.llm_client:
            unknown_meds = []
            for med in raw_meds_to_standardize:
                if not med or not med.strip(): continue
                clean = med.strip()
                lower = clean.lower()
                if lower in ("n/a", "na", "nil", "none", ""): continue
                if lower in self.brand_to_generic: continue
                match = process.extractOne(lower, list(self.brand_to_generic.keys()), scorer=fuzz.WRatio)
                if match and match[1] >= FUZZY_THRESHOLD: continue
                unknown_meds.append(clean)
                
            if unknown_meds:
                unknown_meds = list(set(unknown_meds))
                try:
                    mappings = self.llm_client.map_medicines(unknown_meds)
                    for k, v in mappings.items():
                        if isinstance(v, dict):
                            v = v.get("generic_name", k)
                        self.brand_to_generic[k.lower()] = v
                except Exception as e:
                    logger.warning(f"Batch LLM medicine mapping failed: {e}")

        # Standardize discharge medications
        for med in data.get("dischargeMedications", []):
            raw_med = med.get("medicine", "")
            generic, method = self.standardize(raw_med)
            med["generic_name"] = generic
            med["med_standardization_method"] = method
            
            # Standardize frequency
            raw_freq = med.get("frequency", "")
            med["frequency"] = self.standardize_frequency(raw_freq)

        # Standardize in-hospital medications
        raw_meds = data.get("medicineInjectionsInvestigation", [])
        standardized_meds = []
        for raw in raw_meds:
            if isinstance(raw, str):
                generic, method = self.standardize(raw)
                standardized_meds.append({"raw": raw, "generic": generic, "method": method})
            elif isinstance(raw, dict):
                generic, method = self.standardize(raw.get("medicine", raw.get("raw", "")))
                standardized_meds.append({"raw": str(raw), "generic": generic, "method": method})
        data["medicineInjectionsInvestigation_standardized"] = standardized_meds

        return doc_record
