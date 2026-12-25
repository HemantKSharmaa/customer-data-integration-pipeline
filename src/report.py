"""Plain-language batch error report generator."""

from __future__ import annotations


from datetime import datetime
from pathlib import Path
from typing import Any


def build_error_report(
    file_name: str,
    source_type: str,
    total_rows: int,
    loaded_rows: int,
    duplicate_rows: int,
    rejected_items: list[dict[str, Any]],
    batch_id: int | str = "dry-run",
) -> str:
    """Create a readable plain-language summary for one ingestion batch."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"Batch Error Report — {file_name}",
        "=" * 54,
        f"Batch ID       : {batch_id}",
        f"Source Type    : {source_type.upper()}",
        f"Generated At   : {timestamp}",
        f"Total Rows     : {total_rows}",
        f"Loaded Cleanly : {loaded_rows}",
        f"Duplicates     : {duplicate_rows}",
        f"Rejected Rows  : {len(rejected_items)}",
        "",
    ]

    if not rejected_items:
        lines.append("Result: All non-duplicate records passed validation with zero errors.")
    else:
        lines.append("Rejected Record Details:")
        lines.append("-" * 54)
        for item in rejected_items:
            row_num = item["source_row_num"]
            reasons = "; ".join(item["errors"])
            lines.append(f"• Row {row_num}: {reasons}")
        lines.append("")
        lines.append(
            "Next Step: Review rejected rows in the quarantine_records table, "
            "fix the source file, and re-run the pipeline safely."
        )

    return "\n".join(lines) + "\n"


def save_report(report_text: str, reports_dir: Path, file_stem: str) -> Path:
    """Write the batch error report to reports/<stem>_<timestamp>.txt."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = reports_dir / f"{file_stem}_{stamp}_report.txt"
    out_path.write_text(report_text, encoding="utf-8")
    return out_path
