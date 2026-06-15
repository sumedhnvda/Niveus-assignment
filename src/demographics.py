"""
Step 3: Demographic Standardization
Standardizes age, gender, and dates using deterministic rules (no LLM).
"""

import re
import logging
from datetime import datetime

logger = logging.getLogger("medical_pipeline")

# Date formats to try (order matters — most specific first)
DATE_FORMATS = [
    "%d/%b/%Y",     # 08/Oct/2025
    "%d-%b-%Y",     # 07-Oct-2025
    "%d-%m-%Y",     # 09-10-2025
    "%d/%m/%Y",     # 04-10-2025
    "%Y-%m-%d",     # 2025-10-09
    "%m/%d/%Y",     # 10/09/2025
    "%d %b %Y",     # 09 Oct 2025
    "%d %B %Y",     # 09 October 2025
    "%Y/%m/%d",     # 2025/10/09
    "%b %d, %Y",    # Oct 09, 2025
    "%B %d, %Y",    # October 09, 2025
]

# Gender normalization map
GENDER_MAP = {
    "m": "Male",
    "male": "Male",
    "f": "Female",
    "female": "Female",
    "o": "Other",
    "other": "Other",
    "transgender": "Other",
}


def standardize_age(age_str: str) -> float | int | None:
    """
    Convert age string to decimal years, returning integer rounded to nearest whole year if >= 1.0.
    Examples:
        "33 Years" -> 33
        "33Y11M265D" -> 34
        "33 yrs" -> 33
        "5 months" -> 0.42
        "[AGE REDACTED]" -> None
    """
    if not age_str or "REDACTED" in age_str.upper():
        return None

    age_str = age_str.strip()

    val = None
    # Pattern: 33Y11M265D or similar
    ym_pattern = re.match(
        r"(\d+)\s*[Yy](?:ears?|rs?)?\s*"
        r"(?:(\d+)\s*[Mm](?:onths?)?\s*)?"
        r"(?:(\d+)\s*[Dd](?:ays?)?)?",
        age_str,
    )
    if ym_pattern:
        years = int(ym_pattern.group(1))
        months = int(ym_pattern.group(2) or 0)
        days = int(ym_pattern.group(3) or 0)
        val = years + months / 12 + days / 365

    if val is None:
        # Pattern: just a number (possibly with "years"/"yrs")
        num_pattern = re.match(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?|y)?$", age_str, re.IGNORECASE)
        if num_pattern:
            val = float(num_pattern.group(1))

    if val is None:
        # Pattern: months only
        month_pattern = re.match(r"(\d+)\s*(?:months?|mos?|m)$", age_str, re.IGNORECASE)
        if month_pattern:
            val = int(month_pattern.group(1)) / 12

    if val is None:
        # Pattern: days only
        day_pattern = re.match(r"(\d+)\s*(?:days?|d)$", age_str, re.IGNORECASE)
        if day_pattern:
            val = int(day_pattern.group(1)) / 365

    if val is not None:
        if val >= 1.0:
            return int(round(val))
        return round(val, 2)

    logger.warning(f"Could not parse age: '{age_str}'")
    return None



def standardize_gender(gender_str: str) -> str | None:
    """Normalize gender to 'Male', 'Female', or 'Other'."""
    if not gender_str or "REDACTED" in gender_str.upper():
        return None

    normalized = gender_str.strip().lower()
    return GENDER_MAP.get(normalized, None)


import os

def standardize_date(date_str: str) -> str | None:
    """
    Convert various date formats to a configurable standard format.
    Controlled by OUTPUT_DATE_FORMAT env variable (default: %Y-%m-%d).
    Returns None if parsing fails.
    """
    if not date_str or "REDACTED" in date_str.upper():
        return None

    date_str = date_str.strip()
    target_format = os.environ.get("OUTPUT_DATE_FORMAT", "%Y-%m-%d")

    # Skip placeholder dates
    if date_str.upper() in ("DD/MM/YYYY", "N/A", "NA", ""):
        return None

    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(date_str, fmt)
            return parsed.strftime(target_format)
        except ValueError:
            continue

    # Try dateutil as fallback
    try:
        from dateutil import parser as dateutil_parser
        parsed = dateutil_parser.parse(date_str, dayfirst=True)
        return parsed.strftime(target_format)
    except Exception:
        pass

    logger.warning(f"Could not parse date: '{date_str}'")
    return None


def standardize_demographics(doc_record: dict) -> dict:
    """
    Apply demographic standardization to a classified document record.
    Modifies the record in-place and returns it.
    """
    data = doc_record["data"]
    classifier = doc_record["classifier"]

    if classifier == "discharge_summary":
        # Standardize age
        raw_age = data.get("age", "")
        data["age_standardized"] = standardize_age(raw_age)

        # Standardize gender
        raw_gender = data.get("gender", "")
        data["gender_standardized"] = standardize_gender(raw_gender)

        # Standardize dates
        for date_field in ["admissionDate", "dischargeDate"]:
            raw_date = data.get(date_field, "")
            data[f"{date_field}_standardized"] = standardize_date(raw_date)

    elif classifier == "lab_report":
        basic_info = data.get("basic_info", {})

        # Standardize age
        raw_age = basic_info.get("age", "")
        basic_info["age_standardized"] = standardize_age(raw_age)

        # Standardize gender
        raw_gender = basic_info.get("gender", "")
        basic_info["gender_standardized"] = standardize_gender(raw_gender)

        # Standardize dates
        for date_field in ["reports_date", "bill_date"]:
            raw_date = basic_info.get(date_field, "")
            # Skip if it's not a date (e.g., bill_date="LAB10945")
            if raw_date and not re.match(r"^[A-Z]{2,}", raw_date):
                basic_info[f"{date_field}_standardized"] = standardize_date(raw_date)
            else:
                basic_info[f"{date_field}_standardized"] = None

    return doc_record
