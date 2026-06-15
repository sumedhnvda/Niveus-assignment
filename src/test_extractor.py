"""
Step 4: Test Extraction
Separates numeric values from units in test results using regex.
No LLM — purely deterministic.
"""

import re
import logging

logger = logging.getLogger("medical_pipeline")

# Regex patterns for extracting value and unit from result strings
RESULT_PATTERNS = [
    # "13.7 g/dl" or "4,290 cells/cu.mm"
    re.compile(r"^[HhLl]?\s*(\d[\d,]*\.?\d*)\s+(.+)$"),
    # "13.7g/dl" (no space)
    re.compile(r"^[HhLl]?\s*(\d[\d,]*\.?\d*)\s*([a-zA-Z%/].*)$"),
    # Just a number: "91" or "0.70"
    re.compile(r"^[HhLl]?\s*(\d[\d,]*\.?\d*)\s*$"),
]

# Qualitative results that should not be split
QUALITATIVE_RESULTS = {
    "POSITIVE", "NEGATIVE", "REACTIVE", "NON-REACTIVE", "NON REACTIVE",
    "DETECTED", "NOT DETECTED", "ABSENT", "PRESENT", "NORMAL",
    "ABNORMAL", "TRACE", "NIL", "ADEQUATE", "INADEQUATE",
    "PALE YELLOW", "STRAW", "DARK YELLOW", "AMBER", "CLEAR",
    "SLIGHTLY TURBID", "TURBID", "TRANSPARENT",
    "NO GROWTH", "NO GROWTH AFTER 48 HOURS OF INCUBATION",
    "ALERT",
}

# Patterns that indicate a high/low flag prefix
FLAG_PATTERN = re.compile(r"^([HhLl])\s+(.+)$")


def extract_test_value(result_str: str, existing_unit: str = "") -> dict:
    """
    Extract numeric value, unit, and flag from a result string.

    Args:
        result_str: Raw result string (e.g., "13.7 g/dl", "POSITIVE", "L 0.2 %")
        existing_unit: Unit from the JSON structure (used if not extractable from result)

    Returns:
        {
            "raw_result": str,
            "numeric_value": float | None,
            "extracted_unit": str,
            "is_qualitative": bool,
            "qualitative_value": str | None,
            "flag": str | None  ("H" for high, "L" for low)
        }
    """
    if not result_str or result_str.strip() == "":
        return {
            "raw_result": result_str,
            "numeric_value": None,
            "extracted_unit": existing_unit,
            "is_qualitative": False,
            "qualitative_value": None,
            "flag": None,
        }

    result_str = result_str.strip()

    # Check for qualitative results first
    upper_result = result_str.upper().strip()
    if upper_result in QUALITATIVE_RESULTS or any(
        upper_result.startswith(q) for q in QUALITATIVE_RESULTS
    ):
        return {
            "raw_result": result_str,
            "numeric_value": None,
            "extracted_unit": existing_unit,
            "is_qualitative": True,
            "qualitative_value": result_str,
            "flag": None,
        }

    # Check for H/L flag prefix
    flag = None
    flag_match = FLAG_PATTERN.match(result_str)
    if flag_match:
        flag = flag_match.group(1).upper()
        result_str = flag_match.group(2).strip()

    # Check for titer format (1:40, 1:80, etc.)
    titer_match = re.match(r"^(\d+:\d+)\s*(.*)$", result_str)
    if titer_match:
        return {
            "raw_result": result_str,
            "numeric_value": None,
            "extracted_unit": existing_unit,
            "is_qualitative": True,
            "qualitative_value": titer_match.group(1),
            "flag": flag,
        }

    # Check for range-like results (e.g., "2-4 /hp", "0-5 /hp")
    range_match = re.match(r"^(\d+-\d+)\s*(.*)$", result_str)
    if range_match:
        return {
            "raw_result": result_str,
            "numeric_value": None,
            "extracted_unit": range_match.group(2).strip() or existing_unit,
            "is_qualitative": True,
            "qualitative_value": range_match.group(1),
            "flag": flag,
        }

    # Try numeric extraction patterns
    for pattern in RESULT_PATTERNS:
        match = pattern.match(result_str)
        if match:
            # Extract numeric value
            value_str = match.group(1).replace(",", "")
            try:
                numeric_value = float(value_str)
            except ValueError:
                continue

            # Extract unit (from result or fall back to existing)
            extracted_unit = ""
            if match.lastindex and match.lastindex >= 2:
                extracted_unit = match.group(2).strip()

            return {
                "raw_result": result_str,
                "numeric_value": numeric_value,
                "extracted_unit": extracted_unit or existing_unit,
                "is_qualitative": False,
                "qualitative_value": None,
                "flag": flag,
            }

    # Could not parse — return as-is
    logger.debug(f"Could not extract value from: '{result_str}'")
    return {
        "raw_result": result_str,
        "numeric_value": None,
        "extracted_unit": existing_unit,
        "is_qualitative": True,
        "qualitative_value": result_str,
        "flag": flag,
    }


def parse_range(range_str: str) -> tuple[float | None, float | None]:
    """
    Parse a range string into (low, high) float values.
    Examples:
        "13-17" -> (13.0, 17.0)
        "4000-10000" -> (4000.0, 10000.0)
        "0.66-1.25" -> (0.66, 1.25)
        "Less than 1:80" -> (None, None)
        "" -> (None, None)
    """
    if not range_str or not range_str.strip():
        return None, None

    range_str = range_str.strip()

    # Pattern: "13-17", "4000-10000", "0.66-1.25", "1.5-4.5 lac/cmm"
    match = re.match(r"^(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)(?:\s+[a-zA-Z%/].*)?$", range_str)
    if match:
        return float(match.group(1)), float(match.group(2))

    # Pattern: "02-08" (leading zeros)
    match = re.match(r"^(\d+)\s*[-–]\s*(\d+)(?:\s+[a-zA-Z%/].*)?$", range_str)
    if match:
        return float(match.group(1)), float(match.group(2))

    # Pattern: "Less than X" or "< X"
    match = re.match(r"(?:less\s+than|<)\s*(\d+(?:\.\d+)?)(?:\s+[a-zA-Z%/].*)?", range_str, re.IGNORECASE)
    if match:
        return None, float(match.group(1))

    # Pattern: "Greater than X" or "> X"
    match = re.match(r"(?:greater\s+than|>)\s*(\d+(?:\.\d+)?)(?:\s+[a-zA-Z%/].*)?", range_str, re.IGNORECASE)
    if match:
        return float(match.group(1)), None

    return None, None


def extract_all_test_values(doc_record: dict) -> dict:
    """
    Process all test results in a lab report document.
    Adds extraction data to each test result entry.
    """
    if doc_record["classifier"] != "lab_report":
        return doc_record

    report_details = doc_record["data"].get("report_details", [])

    for test in report_details:
        result_str = test.get("result", "")
        existing_unit = test.get("unit", "")

        extraction = extract_test_value(result_str, existing_unit)

        test["numeric_value"] = extraction["numeric_value"]
        test["extracted_unit"] = extraction["extracted_unit"]
        test["is_qualitative"] = extraction["is_qualitative"]
        test["qualitative_value"] = extraction["qualitative_value"]
        test["result_flag"] = extraction["flag"]

        # Strip unit from result string so it doesn't repeat
        if extraction["numeric_value"] is not None:
            test["result"] = str(extraction["numeric_value"])
        elif extraction["is_qualitative"] and extraction["qualitative_value"]:
            test["result"] = extraction["qualitative_value"]

        # Parse range into low/high
        range_str = test.get("range", "")
        range_low, range_high = parse_range(range_str)
        test["range_low"] = range_low
        test["range_high"] = range_high
        
        # Strip unit from range string so it doesn't repeat
        if range_low is not None and range_high is not None:
            test["range"] = f"{range_low}-{range_high}"
        elif range_low is None and range_high is not None:
            test["range"] = f"< {range_high}"
        elif range_low is not None and range_high is None:
            test["range"] = f"> {range_low}"

    return doc_record

