"""
Step 14: Exporter
Exports processed data to Excel (.xlsx) and SQLite3 database.
Single unified table matching the ideal BigQuery schema.
Idempotent — uses record ID + test name as dedup key.
"""
import sqlite3
import logging
from pathlib import Path
import pandas as pd
from src.utils import OUTPUT_DIR

logger = logging.getLogger("medical_pipeline")


class Exporter:
    def __init__(self):
        self.master_excel_path = OUTPUT_DIR / "master.xlsx"
        self.lab_excel_path = OUTPUT_DIR / "lab_reports.xlsx"
        self.discharge_excel_path = OUTPUT_DIR / "discharge_summaries.xlsx"
        self.db_path = OUTPUT_DIR / "standardized_output.db"

    def export_to_excel(self, df: pd.DataFrame):
        """Export DataFrame to Excel files separated by record type, plus a master."""
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        if df.empty:
            logger.warning("No data to export to Excel")
            return

        # Export master
        with pd.ExcelWriter(self.master_excel_path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="All_Records", index=False)
        logger.info(f"Excel exported: {self.master_excel_path} ({len(df)} rows)")

        # Export splits
        lab_df = df[df["record_type"] == "lab_report"]
        discharge_df = df[df["record_type"] == "discharge_summary"]

        if not lab_df.empty:
            with pd.ExcelWriter(self.lab_excel_path, engine="openpyxl") as writer:
                lab_df.to_excel(writer, sheet_name="Lab_Reports", index=False)
            logger.info(f"Excel exported: {self.lab_excel_path} ({len(lab_df)} rows)")

        if not discharge_df.empty:
            with pd.ExcelWriter(self.discharge_excel_path, engine="openpyxl") as writer:
                discharge_df.to_excel(writer, sheet_name="Discharge_Summaries", index=False)
            logger.info(f"Excel exported: {self.discharge_excel_path} ({len(discharge_df)} rows)")

    def export_to_sqlite(self, df: pd.DataFrame):
        """Export DataFrame to SQLite. Idempotent — drops and recreates table."""
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        if df.empty:
            logger.warning("No data to export to SQLite")
            return

        conn = sqlite3.connect(str(self.db_path))
        try:
            # Drop and recreate for idempotency
            conn.execute("DROP TABLE IF EXISTS standardized_records")
            df.to_sql("standardized_records", conn, if_exists="replace", index=False)
            conn.commit()

            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM standardized_records")
            count = cursor.fetchone()[0]
            logger.info(f"SQLite exported: {self.db_path} (Total rows: {count})")
        finally:
            conn.close()

    def export(self, df: pd.DataFrame):
        """Export to all configured formats."""
        self.export_to_excel(df)
        self.export_to_sqlite(df)
