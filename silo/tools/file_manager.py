"""File export tools — save SOPs and reports as local Markdown files."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from silo.models.sop import SOP
from silo.tools.registry import tool_registry
from silo.utils.logging import get_logger

logger = get_logger(__name__)

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def _safe_filename(text: str) -> str:
    """Convert a string to a safe filename."""
    return re.sub(r"[^\w\-]+", "_", text).strip("_").lower()


@tool_registry.register(
    name="export_sop_markdown",
    description="Export a saved SOP as a Markdown file to data/sops/.",
    input_schema={
        "type": "object",
        "properties": {
            "sop_id": {"type": "string", "description": "UUID of the SOP to export"},
        },
        "required": ["sop_id"],
    },
)
async def export_sop_markdown(sop_id: str, db: AsyncSession) -> dict:
    result = await db.execute(select(SOP).where(SOP.id == sop_id))
    sop = result.scalar_one_or_none()
    if not sop:
        return {"error": f"SOP {sop_id} not found"}

    sops_dir = DATA_DIR / "sops"
    sops_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{_safe_filename(sop.title)}_v{sop.version.replace('.', '_')}.md"
    filepath = sops_dir / filename
    filepath.write_text(sop.to_markdown(), encoding="utf-8")

    logger.info("sop_exported", sop_id=sop_id, path=str(filepath))
    return {"status": "exported", "path": str(filepath), "filename": filename}


@tool_registry.register(
    name="export_report_markdown",
    description="Save a monthly performance report as a Markdown file to data/reports/.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "client_name": {"type": "string"},
            "period": {"type": "string", "description": "e.g. '2026-03' or 'March 2026'"},
            "content": {"type": "string", "description": "Full Markdown content of the report"},
        },
        "required": ["client_id", "client_name", "period", "content"],
    },
)
async def export_report_markdown(
    client_id: str, client_name: str, period: str, content: str, db: AsyncSession
) -> dict:
    reports_dir = DATA_DIR / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{_safe_filename(client_name)}_{_safe_filename(period)}_report.md"
    filepath = reports_dir / filename
    filepath.write_text(content, encoding="utf-8")

    logger.info("report_exported", client_id=client_id, path=str(filepath))
    return {"status": "exported", "path": str(filepath), "filename": filename}
