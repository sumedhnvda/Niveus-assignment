"""
Step 8: Duplicate Detection
Identifies duplicate records using exact match and semantic similarity.
"""
import logging

logger = logging.getLogger("medical_pipeline")


class Deduplicator:
    def __init__(self, embedding_client=None):
        self.embedding_client = embedding_client
        self.seen_doc_ids = set()
        self.seen_trace_ids = set()

    def check_exact_duplicate(self, doc_record: dict) -> bool:
        """Check if document was already processed (exact match on IDs)."""
        meta = doc_record.get("meta", {})
        doc_id = meta.get("documentId", "")
        trace_id = meta.get("traceId", "")
        # Composite key: documentId + document_index
        composite = f"{doc_id}:{doc_record.get('document_index', 0)}"
        if composite in self.seen_doc_ids:
            return True
        self.seen_doc_ids.add(composite)
        if trace_id:
            self.seen_trace_ids.add(trace_id)
        return False

    def check_semantic_duplicate(self, doc_record: dict, all_records: list[dict], threshold: float = 0.95) -> dict | None:
        """Check if document is semantically similar to any existing record."""
        if not self.embedding_client or not self.embedding_client.is_available:
            return None
        data = doc_record["data"]
        classifier = doc_record["classifier"]
        # Build a text fingerprint
        if classifier == "discharge_summary":
            fingerprint = f"{data.get('diagnosis', '')} {data.get('briefHistory', '')} {data.get('patientName', '')}"
        elif classifier == "lab_report":
            bi = data.get("basic_info", {})
            tests = [t.get("test_name", "") for t in data.get("report_details", [])[:5]]
            fingerprint = f"{bi.get('patient_name', '')} {bi.get('reports_date', '')} {' '.join(tests)}"
        else:
            return None
        if not fingerprint.strip():
            return None
        query_emb = self.embedding_client.get_embedding(fingerprint)
        if query_emb is None:
            return None
        for other in all_records:
            if other is doc_record:
                continue
            if other["classifier"] != classifier:
                continue
            other_data = other["data"]
            if classifier == "discharge_summary":
                other_fp = f"{other_data.get('diagnosis', '')} {other_data.get('briefHistory', '')} {other_data.get('patientName', '')}"
            elif classifier == "lab_report":
                bi = other_data.get("basic_info", {})
                tests = [t.get("test_name", "") for t in other_data.get("report_details", [])[:5]]
                other_fp = f"{bi.get('patient_name', '')} {bi.get('reports_date', '')} {' '.join(tests)}"
            else:
                continue
            other_emb = self.embedding_client.get_embedding(other_fp)
            if other_emb is not None:
                sim = self.embedding_client.cosine_similarity(query_emb, other_emb)
                if sim >= threshold:
                    return {"duplicate_of": other["record_id"], "similarity": sim}
        return None

    def deduplicate(self, documents: list[dict]) -> list[dict]:
        """Remove exact duplicates and flag semantic duplicates."""
        unique = []
        duplicates_removed = 0
        semantic_flags = 0
        for doc in documents:
            if self.check_exact_duplicate(doc):
                duplicates_removed += 1
                logger.info(f"  Exact duplicate removed: {doc['source_file']} doc#{doc['document_index']}")
                continue
            # Check semantic duplicates against already-accepted records
            sem_dup = self.check_semantic_duplicate(doc, unique)
            if sem_dup:
                doc["duplicate_flag"] = sem_dup
                semantic_flags += 1
                logger.info(f"  Semantic duplicate flagged: {doc['source_file']} (sim={sem_dup['similarity']:.3f})")
            else:
                doc["duplicate_flag"] = None
            unique.append(doc)
        logger.info(f"Dedup: {duplicates_removed} exact removed, {semantic_flags} semantic flagged, {len(unique)} kept")
        return unique
