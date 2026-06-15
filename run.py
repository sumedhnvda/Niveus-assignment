#!/usr/bin/env python3
"""
CLI entry point for the Medical JSON Standardization Pipeline.

Usage:
    python run.py                             # Process files from input/
    python run.py --input-dir /path/to/jsons  # Process from custom directory
"""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables
load_dotenv()


def main():
    parser = argparse.ArgumentParser(
        description="Medical JSON Standardization Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run.py                                    # Process from input/ folder
  python run.py --input-dir ./json_samples/        # Process from custom folder
        """,
    )

    parser.add_argument(
        "--input-dir",
        type=str,
        default=None,
        help="Directory containing JSON files to process (default: input/)",
    )

    args = parser.parse_args()

    # Determine input directory
    if args.input_dir:
        input_dir = Path(args.input_dir)
    else:
        input_dir = Path(__file__).parent / "input"

    if not input_dir.exists():
        print(f"Error: Input directory does not exist: {input_dir}")
        sys.exit(1)

    # Run the pipeline
    from src.pipeline import run_pipeline
    run_pipeline(input_dir=input_dir)


if __name__ == "__main__":
    main()
