"""Calendar export tools — save content calendars as CSV files to data/content/."""

from __future__ import annotations

import csv
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from silo.models.client import ClientProfile
from silo.models.content import ContentItem
from silo.tools.registry import tool_registry
from silo.utils.logging import get_logger

logger = get_logger(__name__)

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def _safe_filename(text: str) -> str:
    return re.sub(r"[^\w\-]+", "_", text).strip("_").lower()


@tool_registry.register(
    name="export_content_calendar_csv",
    description="Export a client's content calendar as a CSV file to data/content/.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "month": {
                "type": "string",
                "description": "Month label, e.g. '2026-04' or 'April 2026'",
            },
        },
        "required": ["client_id", "month"],
    },
)
async def export_content_calendar_csv(
    client_id: str, month: str, db: AsyncSession
) -> dict:
    # Load client name
    client_result = await db.execute(
        select(ClientProfile).where(ClientProfile.id == client_id)
    )
    client = client_result.scalar_one_or_none()
    client_name = client.business_name if client else client_id

    # Load content items
    items_result = await db.execute(
        select(ContentItem)
        .where(ContentItem.client_id == client_id)
        .where(ContentItem.status.in_(["draft", "approved", "scheduled"]))
        .order_by(ContentItem.scheduled_date)
    )
    items = items_result.scalars().all()

    if not items:
        return {"error": "No content items found for this client"}

    content_dir = DATA_DIR / "content"
    content_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{_safe_filename(client_name)}_{_safe_filename(month)}_calendar.csv"
    filepath = content_dir / filename

    rows = [item.to_calendar_row() for item in items]
    if rows:
        with filepath.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    logger.info("calendar_exported", client_id=client_id, path=str(filepath), count=len(rows))
    return {
        "status": "exported",
        "path": str(filepath),
        "filename": filename,
        "row_count": len(rows),
    }
