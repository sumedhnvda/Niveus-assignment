"""
Step 2: Document Classification
Identifies document type from JSON data using rule-based classification
with LLM fallback for ambiguous cases.
"""

import json
import logging

logger = logging.getLogger("medical_pipeline")

# Known classifier values from the upstream OCR API
KNOWN_CLASSIFIERS = {
    "lab_report",
    "discharge_summary",
    "prescription",
    "radiology_report",
    "clinical_notes",
    "vitals",
}

# Key normalization mappings (lowercase_no_underscores -> standard key)
DISCHARGE_KEY_MAP = {
    "patientname": "patientName", "patient_name": "patientName", "patient": "patientName", "name": "patientName",
    "age": "age", "gender": "gender", "sex": "gender",
    "hospitalname": "hospitalName", "hospital_name": "hospitalName",
    "hospitaladdress": "hospitalAddress", "hospital_address": "hospitalAddress",
    "doctorname": "doctorName", "doctor_name": "doctorName", "doctor": "doctorName",
    "ward": "ward",
    "admissiondate": "admissionDate", "admission_date": "admissionDate", "doa": "admissionDate",
    "dischargedate": "dischargeDate", "discharge_date": "dischargeDate", "dod": "dischargeDate",
    "diagnosis": "diagnosis", "diagnoses": "diagnosis",
    "briefhistory": "briefHistory", "brief_history": "briefHistory", "history": "briefHistory",
    "generalexaminations": "generalExaminations", "general_examinations": "generalExaminations",
    "recommendations": "recommendations", "advice": "recommendations",
    "postdischargeadvice": "postDischargeAdvice", "post_discharge_advice": "postDischargeAdvice",
    "dischargemedications": "dischargeMedications", "discharge_medications": "dischargeMedications", "medications": "dischargeMedications",
    "medicineinjectionsinvestigation": "medicineInjectionsInvestigation",
    "medicine_injections_investigation": "medicineInjectionsInvestigation",
    "courseduringhospitalisation": "courseDuringHospitalisation",
    "course_during_hospitalisation": "courseDuringHospitalisation",
    "courseduringhospitalization": "courseDuringHospitalisation",
}

LAB_KEY_MAP = {
    "reportdetails": "report_details", "report_details": "report_details",
    "basicinfo": "basic_info", "basic_info": "basic_info",
}

LAB_BASIC_INFO_MAP = {
    "patientname": "patient_name", "patient_name": "patient_name", "name": "patient_name",
    "uhid": "uhid", "age": "age", "gender": "gender", "sex": "gender",
    "labname": "lab_or_hospital_name", "lab_or_hospital_name": "lab_or_hospital_name",
    "hospitalname": "lab_or_hospital_name", "hospital_name": "lab_or_hospital_name",
    "reportsdate": "reports_date", "reports_date": "reports_date",
    "reportdate": "reports_date", "report_date": "reports_date",
    "billdate": "bill_date", "bill_date": "bill_date",
}

LAB_TEST_MAP = {
    "testname": "test_name", "test_name": "test_name", "test": "test_name",
    "result": "result", "value": "result",
    "range": "range", "referencerange": "range", "reference_range": "range",
    "unit": "unit", "units": "unit",
    "testanalytics": "test_analytics", "test_analytics": "test_analytics",
    "pageno": "page_no", "page_no": "page_no",
}


def _clean_key(k: str) -> str:
    """Normalize a key for lookup: lowercase, strip underscores and spaces."""
    return k.lower().replace("_", "").replace(" ", "")


def _normalize_dict(data: dict, key_map: dict) -> dict:
    """Normalize dictionary keys using a mapping."""
    result = {}
    for k, v in data.items():
        clean = _clean_key(k)
        standard_key = key_map.get(clean, k)
        result[standard_key] = v
    return result


def normalize_json_keys(data: dict, doc_type: str) -> dict:
    """Standardize JSON keys to match expected pipeline structure."""
    if not isinstance(data, dict):
        return data

    if doc_type == "discharge_summary":
        normalized = _normalize_dict(data, DISCHARGE_KEY_MAP)
        # Ensure list fields exist
        for field in ["dischargeMedications", "medicineInjectionsInvestigation", "courseDuringHospitalisation"]:
            if field not in normalized:
                normalized[field] = []
            elif not isinstance(normalized[field], list):
                normalized[field] = [normalized[field]]
        # Normalize medication dicts
        if isinstance(normalized.get("dischargeMedications"), list):
            meds = []
            for med in normalized["dischargeMedications"]:
                if isinstance(med, dict):
                    meds.append(med)
                elif isinstance(med, str):
                    meds.append({"medicine": med, "dose": "", "frequency": ""})
            normalized["dischargeMedications"] = meds
        return normalized

    elif doc_type == "lab_report":
        normalized = _normalize_dict(data, LAB_KEY_MAP)
        # Normalize basic_info
        if "basic_info" in normalized and isinstance(normalized["basic_info"], dict):
            normalized["basic_info"] = _normalize_dict(normalized["basic_info"], LAB_BASIC_INFO_MAP)
        else:
            normalized["basic_info"] = {}
        # Normalize report_details
        if "report_details" in normalized and isinstance(normalized["report_details"], list):
            normalized["report_details"] = [
                _normalize_dict(t, LAB_TEST_MAP) if isinstance(t, dict) else t
                for t in normalized["report_details"]
            ]
        else:
            normalized["report_details"] = []
        return normalized

    return data


def classify_documents(records: list[dict], llm_client=None) -> list[dict]:
    """
    Classify each responseDetail in every record.
    Most files already have a 'classifier' field from the upstream API.
    Uses LLM only for unknown/missing classifiers.

    Returns flattened list of classified document records.
    """
    classified = []

    for record in records:
        raw = record["raw_data"]
        response_details = raw.get("data", {}).get("responseDetails", [])
        meta_details = raw.get("data", {}).get("metaDetails", [])

        # Extract meta into a flat dict
        meta = {}
        for m in meta_details:
            meta[m.get("key", "")] = m.get("value", "")

        # Add top-level identifiers
        meta["documentId"] = raw.get("data", {}).get("documentId", "")
        meta["traceId"] = raw.get("traceId", "")
        meta["correlationId"] = raw.get("data", {}).get("correlationId", "")

        for idx, detail in enumerate(response_details):
            classifier = detail.get("classifier", "").lower().strip()
            data = detail.get("data", {})

            # Rule-based validation
            if classifier not in KNOWN_CLASSIFIERS:
                classifier = _infer_classifier(data, llm_client)

            # Normalize keys based on document type
            data = normalize_json_keys(data, classifier)

            doc_record = {
                "record_id": record["record_id"],
                "source_file": record["source_file"],
                "ingestion_time": record["ingestion_time"],
                "document_index": idx,
                "classifier": classifier,
                "data": data,
                "meta": meta,
                "status": detail.get("status", ""),
            }
            classified.append(doc_record)
            logger.info(f"  [{record['source_file']}] doc #{idx}: {classifier}")

    logger.info(f"Classified {len(classified)} document(s) from {len(records)} file(s)")
    return classified


def _infer_classifier(data: dict, llm_client=None) -> str:
    """Infer document type from content structure."""
    keys = set(k.lower() for k in data.keys())

    # Rule-based inference
    if "report_details" in keys and "basic_info" in keys:
        return "lab_report"
    if "diagnosis" in keys and ("admissiondate" in keys or "admission_date" in keys):
        return "discharge_summary"
    if "dischargemedications" in keys or "discharge_medications" in keys:
        return "discharge_summary"
    if "report_details" in keys:
        return "lab_report"

    # LLM fallback
    if llm_client:
        try:
            snippet = json.dumps(data, default=str)[:1000]
            return llm_client.classify_document(snippet)
        except Exception as e:
            logger.warning(f"LLM classification failed: {e}")

    return "unknown"
