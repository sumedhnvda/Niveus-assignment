"""
Shared utilities for the Medical JSON Standardization Pipeline.
"""

import logging
from pathlib import Path
from datetime import datetime

from rich.logging import RichHandler
from rich.console import Console

console = Console()

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent
INPUT_DIR = PROJECT_ROOT / "input"
OUTPUT_DIR = PROJECT_ROOT / "output"
CONFIG_DIR = PROJECT_ROOT / "config"
LOGS_DIR = PROJECT_ROOT / "logs"


def setup_logging() -> logging.Logger:
    """Configure rich logging for the pipeline."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    log_file = LOGS_DIR / f"pipeline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[
            RichHandler(console=console, rich_tracebacks=True),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )

    logger = logging.getLogger("medical_pipeline")
    logger.info(f"Logging to: {log_file}")
    return logger


def ensure_dirs():
    """Create all required directories."""
    for d in [INPUT_DIR, OUTPUT_DIR, CONFIG_DIR, LOGS_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def generate_record_id() -> str:
    """Generate a unique record identifier."""
    import uuid
    return str(uuid.uuid4())[:12]
