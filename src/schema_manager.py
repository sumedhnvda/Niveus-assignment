"""
Schema Manager
Converts processed documents into flat DataFrames matching the ideal output schema.
Uses LONG format: one row per test result (lab) or one row per medication (discharge).
"""
import logging
from datetime import datetime

import pandas as pd

logger = logging.getLogger("medical_pipeline")

IDEAL_COLUMNS = [
    "id", "document_id", "record_type", "file_gcs_path", "trace_id", 
    "correlation_id", "source_system", "claim_no", "nt_code", 
    "consumer_client_id", "destination_identifier", "patient_name", 
    "age", "gender", "uhid", "hospital_name", "doctor_name", 
    "bill_date", "reports_date", "test_name_canonical", 
    "test_name_original", "result_value", "result_text", 
    "unit_canonical", "unit_original", "range_low", "range_high", 
    "range_text", "test_analytics", "normalization_method", 
    "normalization_confidence", "admission_date", "discharge_date", 
    "diagnosis", "brief_history", "general_examinations", 
    "recommendations", "hospital_address", "ward", 
    "post_discharge_advice", "medicine", "dose", "frequency", 
    "medicine_type", "processed_at", "ingested_at", "basic_info_age", 
    "basic_info_bill_date", "medicine_injections_investigation", 
    "discharge_medications_dose", "metadetails", 
    "discharge_medications_frequency", "discharge_medications_medicine", 
    "lab_or_hospital_name", "report_details_page_no", 
    "report_details_range", "report_details_result", 
    "report_details_test_analytics", "report_details_test_name", 
    "report_details_unit", "age_text", "other_med_inj_investigations", 
    "report_date", "course_during_hospitalisation", "page_number", 
    "range_text_original", "medication_dose", "result_text_original", 
    "medication_frequency", "course_during_hospitalization", 
    "medication_name", "page_no", "test_name", "medication_medicine", 
    "result", "unit", "age_years", "range"
]

class SchemaManager:
    """Converts processed document records into a single unified DataFrame."""

    def _get_common_fields(self, doc_record: dict) -> dict:
        """Helper to extract and map common fields for both types."""
        data = doc_record.get("data", {})
        basic_info = data.get("basic_info", {})
        meta = doc_record.get("meta", {})
        
        # Decide if we pull basic_info or data directly based on document type
        # For labs, demographics are usually in basic_info. 
        # For discharge summaries, they are at the top level of data.
        classifier = doc_record.get("classifier", "")
        
        if classifier == "lab_report":
            p_name = basic_info.get("patient_name", "")
            age_std = basic_info.get("age_standardized", basic_info.get("age", ""))
            gender_std = basic_info.get("gender_standardized", "")
            uhid = basic_info.get("uhid", "")
            hosp = basic_info.get("lab_or_hospital_name", "")
            doc_name = ""
            bill_date = basic_info.get("bill_date_standardized", "")
            reports_date = basic_info.get("reports_date_standardized", "")
            hosp_addr = ""
            ward = ""
            adm_date = ""
            dis_date = ""
            diag = ""
            hist = ""
            gen_exam = ""
            recom = ""
            post_dis = ""
            course = ""
            med_inj = ""
        else: # discharge summary
            p_name = data.get("patientName", "")
            age_std = data.get("age_standardized", data.get("age", ""))
            gender_std = data.get("gender_standardized", "")
            uhid = ""
            hosp = data.get("hospitalName", "")
            doc_name = data.get("doctorName", "")
            bill_date = ""
            reports_date = ""
            hosp_addr = data.get("hospitalAddress", "")
            ward = data.get("ward", "")
            adm_date = data.get("admissionDate_standardized", "")
            dis_date = data.get("dischargeDate_standardized", "")
            diag = data.get("diagnosis", "")
            hist = data.get("briefHistory", "")
            gen_exam = data.get("generalExaminations", "")
            recom = data.get("recommendations", "")
            post_dis = data.get("postDischargeAdvice", "")
            course = "; ".join(data.get("courseDuringHospitalisation", []) or [])
            med_inj_list = data.get("medicineInjectionsInvestigation_standardized") or data.get("medicineInjectionsInvestigation") or []
            med_inj = "; ".join([m.get("raw", m) if isinstance(m, dict) else str(m) for m in med_inj_list])

        common = {
            "id": doc_record.get("record_id", ""),
            "document_id": meta.get("documentId", ""),
            "record_type": classifier,
            "file_gcs_path": doc_record.get("source_file", ""),
            "trace_id": meta.get("traceId", ""),
            "correlation_id": meta.get("correlationId", ""),
            "source_system": meta.get("source_system", ""),
            "claim_no": meta.get("claim_no", ""),
            "nt_code": meta.get("nt_code", ""),
            "consumer_client_id": meta.get("ConsumerClientId", ""),
            "destination_identifier": meta.get("DestinationIdentifier", ""),
            "patient_name": p_name,
            "age": age_std,
            "gender": gender_std,
            "uhid": uhid,
            "hospital_name": hosp,
            "doctor_name": doc_name,
            "bill_date": bill_date,
            "reports_date": reports_date,
            "admission_date": adm_date,
            "discharge_date": dis_date,
            "diagnosis": diag,
            "brief_history": hist,
            "general_examinations": gen_exam,
            "recommendations": recom,
            "hospital_address": hosp_addr,
            "ward": ward,
            "post_discharge_advice": post_dis,
            "processed_at": datetime.now().isoformat(),
            "ingested_at": doc_record.get("ingestion_time", ""),
            "basic_info_age": age_std,
            "basic_info_bill_date": bill_date,
            "medicine_injections_investigation": med_inj,
            "metadetails": "",
            "lab_or_hospital_name": hosp,
            "age_text": age_std,
            "other_med_inj_investigations": "",
            "report_date": reports_date,
            "course_during_hospitalisation": course,
            "course_during_hospitalization": course,
            "age_years": age_std,
            
            # Fields initialized to empty, overriden by specific rows
            "test_name_canonical": "",
            "test_name_original": "",
            "result_value": None,
            "result_text": "",
            "unit_canonical": "",
            "unit_original": "",
            "range_low": None,
            "range_high": None,
            "range_text": "",
            "test_analytics": "",
            "normalization_method": "",
            "normalization_confidence": None,
            "medicine": "",
            "dose": "",
            "frequency": "",
            "medicine_type": "",
            "discharge_medications_dose": "",
            "discharge_medications_frequency": "",
            "discharge_medications_medicine": "",
            "report_details_page_no": "",
            "report_details_range": "",
            "report_details_result": "",
            "report_details_test_analytics": "",
            "report_details_test_name": "",
            "report_details_unit": "",
            "page_number": "",
            "range_text_original": "",
            "medication_dose": "",
            "result_text_original": "",
            "medication_frequency": "",
            "medication_name": "",
            "page_no": "",
            "test_name": "",
            "medication_medicine": "",
            "result": "",
            "unit": "",
            "range": ""
        }
        return common

    def _extract_medicine_type(self, med_name: str, dose: str, current_type: str) -> str:
        """Extracts medicine type (TAB, INJ, CAP, etc.) from the name or dose."""
        import re
        if current_type and str(current_type).strip().upper() not in ("NONE", "NULL", "N/A"):
            return str(current_type).strip().upper()
            
        name_upper = str(med_name).upper()
        # Common prefixes or standalone words
        prefixes = {
            r"\bTAB\.?\b": "TAB",
            r"\bTABLET\.?\b": "TAB",
            r"\bCAP\.?\b": "CAP",
            r"\bCAPSULE\.?\b": "CAP",
            r"\bINJ\.?\b": "INJ",
            r"\bINJECTION\.?\b": "INJ",
            r"\bIV\b": "INJ",
            r"\bI\.V\.?\b": "INJ",
            r"\bSYP\.?\b": "SYP",
            r"\bSYRUP\b": "SYP",
            r"\bPOWDER\b": "POWDER",
            r"\bPWD\.?\b": "POWDER",
            r"\bDROP(?:S)?\b": "DROP",
            r"\bOINTMENT\b": "OINTMENT",
            r"\bOINT\.?\b": "OINTMENT",
            r"\bCREAM\b": "CREAM"
        }
        
        for pattern, canon_type in prefixes.items():
            if re.search(pattern, name_upper):
                return canon_type
                
        if dose:
            m = re.match(r"^[\d\.]+\s*([a-zA-Z]+.*)?$", str(dose).strip())
            if m and m.group(1):
                return m.group(1).strip().upper()
                
        return "None"

    def build_lab_rows(self, doc_record: dict) -> list[dict]:
        """Convert a lab report into multiple rows — one per test result."""
        data = doc_record.get("data", {})
        common = self._get_common_fields(doc_record)
        
        rows = []
        for test in data.get("report_details", []):
            row = common.copy()
            test_orig = test.get("test_name", "")
            test_can = test.get("canonical_test_name", "")
            
            row["id"] = f"{doc_record.get('record_id', '')}_{test_can or test_orig}"
            row["test_name_canonical"] = test_can
            row["test_name_original"] = test_orig
            row["test_name"] = test_can if test_can else test_orig
            row["report_details_test_name"] = test_orig
            
            row["result_value"] = test.get("numeric_value")
            row["result_text"] = test.get("result", "")
            row["result_text_original"] = test.get("result", "")
            row["result"] = test.get("result", "")
            row["report_details_result"] = test.get("result", "")
            
            row["unit_canonical"] = test.get("standardized_unit", "")
            row["unit_original"] = test.get("unit", "")
            row["unit"] = test.get("unit", "")
            row["report_details_unit"] = test.get("unit", "")
            
            row["range_low"] = test.get("range_low")
            row["range_high"] = test.get("range_high")
            row["range_text"] = test.get("range", "")
            row["range_text_original"] = test.get("range", "")
            row["range"] = test.get("range", "")
            row["report_details_range"] = test.get("range", "")
            
            row["test_analytics"] = test.get("analytics", "")
            row["report_details_test_analytics"] = test.get("analytics", "")
            
            row["normalization_method"] = test.get("standardization_method", "")
            row["normalization_confidence"] = test.get("standardization_confidence", 0.0)
            
            page_no = str(test.get("page_no", ""))
            row["page_no"] = page_no
            row["page_number"] = page_no
            row["report_details_page_no"] = page_no
            
            rows.append(row)

        if not rows:
            rows.append(common)

        # Ensure all columns exist and drop any extra
        final_rows = []
        for r in rows:
            final_rows.append({col: r.get(col, "" if "value" not in col and "low" not in col and "high" not in col and "confidence" not in col else None) for col in IDEAL_COLUMNS})
        return final_rows

    def build_discharge_rows(self, doc_record: dict) -> list[dict]:
        """Convert a discharge summary into multiple rows — one per medication."""
        data = doc_record.get("data", {})
        common = self._get_common_fields(doc_record)

        rows = []
        meds = data.get("dischargeMedications", [])
        import re
        for med in meds:
            if not isinstance(med, dict):
                continue
            row = common.copy()
            med_name = med.get("medicine", "")
            generic_name = med.get("generic_name", "")
            # use generic name if available, otherwise raw medicine
            effective_med_name = generic_name if generic_name else med_name
            
            row["id"] = f"{doc_record.get('record_id', '')}_{med_name}"
            
            row["medicine"] = med_name
            row["medication_medicine"] = med_name
            row["discharge_medications_medicine"] = med_name
            row["medication_name"] = effective_med_name # map generic/name here
            
            raw_dose = str(med.get("dose", "")).strip()
            dose_val = raw_dose
            
            if raw_dose:
                m = re.match(r"^([\d\.]+)\s*([a-zA-Z]+.*)?$", raw_dose)
                if m:
                    dose_val = m.group(1)
            
            med_type = self._extract_medicine_type(med_name, raw_dose, str(med.get("type", "")).strip())
            
            row["dose"] = dose_val
            row["medication_dose"] = dose_val
            row["discharge_medications_dose"] = dose_val
            
            freq = med.get("frequency", "")
            row["frequency"] = freq
            row["medication_frequency"] = freq
            row["discharge_medications_frequency"] = freq
            
            row["medicine_type"] = med_type
            rows.append(row)

        if not rows:
            rows.append(common)

        # Ensure all columns exist and drop any extra
        final_rows = []
        for r in rows:
            final_rows.append({col: r.get(col, "" if "value" not in col and "low" not in col and "high" not in col and "confidence" not in col else None) for col in IDEAL_COLUMNS})
        return final_rows

    def documents_to_dataframe(self, documents: list[dict]) -> pd.DataFrame:
        """Convert all documents into a single unified DataFrame."""
        all_rows = []
        lab_count = 0
        discharge_count = 0

        for doc in documents:
            if doc["classifier"] == "lab_report":
                all_rows.extend(self.build_lab_rows(doc))
                lab_count += 1
            elif doc["classifier"] == "discharge_summary":
                all_rows.extend(self.build_discharge_rows(doc))
                discharge_count += 1

        df = pd.DataFrame(all_rows, columns=IDEAL_COLUMNS) if all_rows else pd.DataFrame(columns=IDEAL_COLUMNS)

        logger.info(f"Schema: {lab_count} lab reports, {discharge_count} discharge summaries -> {len(all_rows)} rows")
        if not df.empty:
            logger.info(f"  Columns: {len(df.columns)}")

        return df
