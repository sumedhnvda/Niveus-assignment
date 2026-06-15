"""
Step 1: JSON Ingestion
Reads JSON files from input directory, assigns metadata, generates record IDs.
"""

import json
import logging
from pathlib import Path
from datetime import datetime

from src.utils import generate_record_id

logger = logging.getLogger("medical_pipeline")


def ingest_json_files(input_dir: Path) -> list[dict]:
    """
    Load all JSON files from the input directory.
    Returns a list of dicts with structure:
    {
        "record_id": str,
        "source_file": str,
        "ingestion_time": str,
        "raw_data": dict  (the parsed JSON)
    }
    """
    json_files = sorted(input_dir.glob("*.json"))

    if not json_files:
        logger.warning(f"No JSON files found in {input_dir}")
        return []

    logger.info(f"Found {len(json_files)} JSON file(s) in {input_dir}")

    records = []
    for filepath in json_files:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            record = {
                "record_id": generate_record_id(),
                "source_file": filepath.name,
                "source_path": str(filepath),
                "ingestion_time": datetime.now().isoformat(),
                "raw_data": data,
            }
            records.append(record)
            logger.info(f"  ✓ Loaded: {filepath.name}")

        except json.JSONDecodeError as e:
            logger.error(f"  ✗ Invalid JSON in {filepath.name}: {e}")
        except Exception as e:
            logger.error(f"  ✗ Failed to read {filepath.name}: {e}")

    return records
