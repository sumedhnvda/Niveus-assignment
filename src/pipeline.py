"""
Main Pipeline Orchestrator
Coordinates all steps of the Medical JSON Standardization Pipeline.
"""
import logging
from pathlib import Path

from src.utils import setup_logging, ensure_dirs
from src.ingestion import ingest_json_files
from src.classifier import classify_documents
from src.demographics import standardize_demographics
from src.test_extractor import extract_all_test_values
from src.test_standardizer import TestStandardizer
from src.unit_standardizer import UnitStandardizer
from src.medicine_standardizer import MedicineStandardizer
from src.deduplicator import Deduplicator
from src.validator import Validator
from src.outlier_detector import OutlierDetector
from src.analytics import AnalyticsGenerator
from src.schema_manager import SchemaManager
from src.exporter import Exporter

logger = logging.getLogger("medical_pipeline")


def run_pipeline(input_dir: Path):
    """
    Execute the full medical data standardization pipeline.

    Args:
        input_dir: Directory containing JSON files to process
    """
    log = setup_logging()
    ensure_dirs()

    log.info("=" * 60)
    log.info("  Medical JSON Standardization Pipeline")
    log.info("=" * 60)

    # Initialize LLM client (DeepSeek via OpenRouter)
    llm_client = None
    try:
        from src.llm_client import LLMClient
        llm_client = LLMClient()
        log.info(f"✓ LLM client initialized ({llm_client.model})")
    except Exception as e:
        log.warning(f"✗ LLM not available: {e}")
        log.warning("  Pipeline will use local matching only (no LLM fallback)")

    # Initialize embedding client (BGE-M3 via Ollama — local only)
    embedding_client = None
    try:
        from src.embedding_client import EmbeddingClient
        embedding_client = EmbeddingClient()
        if embedding_client.is_available:
            log.info("✓ Ollama embedding client initialized (BGE-M3)")
        else:
            log.warning("✗ Ollama not available. Semantic features disabled.")
            embedding_client = None
    except Exception as e:
        log.warning(f"✗ Embedding client error: {e}")

    # Initialize standardizers
    test_standardizer = TestStandardizer(llm_client, embedding_client)
    unit_standardizer = UnitStandardizer()
    medicine_standardizer = MedicineStandardizer(llm_client)
    deduplicator = Deduplicator(embedding_client)
    validator = Validator()
    outlier_detector = OutlierDetector()
    analytics_generator = AnalyticsGenerator()
    schema_manager = SchemaManager()
    exporter = Exporter()

    # ── Step 1: JSON Ingestion ──
    log.info("\n📥 Step 1: JSON Ingestion")
    records = ingest_json_files(input_dir)
    if not records:
        log.warning("No files to process. Exiting.")
        return

    # ── Step 2: Document Classification + Key Normalization ──
    log.info("\n🏷️  Step 2: Document Classification")
    documents = classify_documents(records, llm_client)

    # ── Step 3: Demographic Standardization ──
    log.info("\n👤 Step 3: Demographic Standardization")
    for doc in documents:
        standardize_demographics(doc)

    # ── Step 4: Test Extraction ──
    log.info("\n🔬 Step 4: Test Value Extraction")
    for doc in documents:
        extract_all_test_values(doc)

    # ── Step 5: Test Name Standardization ──
    log.info("\n📝 Step 5: Test Name Standardization")
    for doc in documents:
        test_standardizer.standardize_document(doc)

    # ── Step 6: Unit Standardization ──
    log.info("\n📏 Step 6: Unit Standardization")
    for doc in documents:
        unit_standardizer.standardize_document(doc)

    # ── Step 7: Medicine Standardization ──
    log.info("\n💊 Step 7: Medicine Standardization")
    for doc in documents:
        medicine_standardizer.standardize_document(doc)

    # ── Step 8: Duplicate Detection ──
    log.info("\n🔍 Step 8: Duplicate Detection")
    documents = deduplicator.deduplicate(documents)

    # ── Step 9: Validation ──
    log.info("\n✅ Step 9: Validation")
    for doc in documents:
        validator.validate_document(doc)

    # ── Step 10: Outlier Detection ──
    log.info("\n📊 Step 10: Outlier Detection")
    for doc in documents:
        outlier_detector.detect_in_document(doc)

    # ── Step 11: Analytics Classification ──
    log.info("\n📈 Step 11: Analytics Classification")
    for doc in documents:
        analytics_generator.generate_for_document(doc)

    # ── Step 12: Schema Flattening ──
    log.info("\n🏗️  Step 12: Schema Flattening")
    df = schema_manager.documents_to_dataframe(documents)

    # ── Step 13: Export ──
    log.info("\n💾 Step 13: Export")
    exporter.export(df)

    log.info("\n" + "=" * 60)
    log.info("  Pipeline Complete! ✨")
    log.info("=" * 60)
