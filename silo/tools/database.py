"""Database CRUD tools — registered into the global tool_registry.

These are the tools agents call to read/write persistent data.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from silo.models.campaign import Campaign
from silo.models.client import ClientProfile
from silo.models.content import ContentItem
from silo.models.metrics import MetricsSnapshot
from silo.models.sop import SOP
from silo.models.workflow_state import WorkflowState, WorkflowStage
from silo.tools.registry import tool_registry


# ── Client tools ──────────────────────────────────────────────────────────────

@tool_registry.register(
    name="create_client_profile",
    description="Create and persist a new client profile in the database.",
    input_schema={
        "type": "object",
        "properties": {
            "business_name": {"type": "string"},
            "industry": {"type": "string"},
            "niche": {"type": "string"},
            "target_audience": {"type": "string"},
            "brand_voice": {"type": "string"},
            "usp": {"type": "string"},
            "primary_contact_name": {"type": "string"},
            "primary_contact_email": {"type": "string"},
            "platforms": {"type": "array", "items": {"type": "string"}},
            "existing_handles": {"type": "object"},
            "follower_counts": {"type": "object"},
            "competitors": {"type": "array", "items": {"type": "string"}},
            "service_tier": {"type": "string", "enum": ["starter", "growth", "agency"]},
            "monthly_post_count": {"type": "integer"},
            "primary_goal": {"type": "string"},
            "timezone": {"type": "string"},
            "website": {"type": "string"},
        },
        "required": [
            "business_name", "industry", "niche", "target_audience",
            "brand_voice", "usp", "primary_contact_name", "primary_contact_email",
            "platforms",
        ],
    },
)
async def create_client_profile(db: AsyncSession, **kwargs: Any) -> dict:
    client_id = str(uuid.uuid4())
    client = ClientProfile(id=client_id, **kwargs)
    db.add(client)

    # Create initial workflow state
    workflow = WorkflowState(
        id=str(uuid.uuid4()),
        client_id=client_id,
        current_stage=WorkflowStage.ONBOARDING,
        history=[],
    )
    db.add(workflow)
    await db.flush()
    return {"client_id": client_id, "status": "created", "business_name": kwargs.get("business_name")}


@tool_registry.register(
    name="get_client_profile",
    description="Retrieve a client profile by ID.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string", "description": "UUID of the client"},
        },
        "required": ["client_id"],
    },
)
async def get_client_profile(client_id: str, db: AsyncSession) -> dict:
    result = await db.execute(select(ClientProfile).where(ClientProfile.id == client_id))
    client = result.scalar_one_or_none()
    if not client:
        return {"error": f"Client {client_id} not found"}
    return client.to_context_dict()


@tool_registry.register(
    name="list_clients",
    description="List all client profiles with their current workflow stage.",
    input_schema={
        "type": "object",
        "properties": {
            "stage_filter": {
                "type": "string",
                "description": "Optional filter by workflow stage",
            }
        },
    },
)
async def list_clients(db: AsyncSession, stage_filter: Optional[str] = None) -> list[dict]:
    stmt = select(ClientProfile)
    result = await db.execute(stmt)
    clients = result.scalars().all()
    rows = []
    for c in clients:
        stage = c.workflow_state.current_stage if c.workflow_state else "unknown"
        if stage_filter and stage != stage_filter:
            continue
        rows.append({
            "id": c.id,
            "business_name": c.business_name,
            "industry": c.industry,
            "platforms": c.platforms,
            "service_tier": c.service_tier,
            "workflow_stage": stage,
        })
    return rows


@tool_registry.register(
    name="update_client_profile",
    description="Update fields on an existing client profile.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "updates": {"type": "object", "description": "Key-value pairs to update"},
        },
        "required": ["client_id", "updates"],
    },
)
async def update_client_profile(client_id: str, updates: dict, db: AsyncSession) -> dict:
    result = await db.execute(select(ClientProfile).where(ClientProfile.id == client_id))
    client = result.scalar_one_or_none()
    if not client:
        return {"error": f"Client {client_id} not found"}
    for key, value in updates.items():
        if hasattr(client, key):
            setattr(client, key, value)
    client.updated_at = datetime.utcnow()
    await db.flush()
    return {"status": "updated", "client_id": client_id, "fields": list(updates.keys())}


# ── Workflow state tools ───────────────────────────────────────────────────────

@tool_registry.register(
    name="get_workflow_state",
    description="Get the current workflow stage and status for a client.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
        },
        "required": ["client_id"],
    },
)
async def get_workflow_state(client_id: str, db: AsyncSession) -> dict:
    result = await db.execute(
        select(WorkflowState).where(WorkflowState.client_id == client_id)
    )
    ws = result.scalar_one_or_none()
    if not ws:
        return {"error": f"No workflow state for client {client_id}"}
    return {
        "client_id": client_id,
        "current_stage": ws.current_stage,
        "previous_stage": ws.previous_stage,
        "stage_entered_at": ws.stage_entered_at.isoformat(),
        "pending_approval": ws.pending_approval,
        "approval_feedback": ws.approval_feedback,
        "history_count": len(ws.history or []),
    }


@tool_registry.register(
    name="update_workflow_stage",
    description="Advance a client's workflow to the next stage.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "new_stage": {
                "type": "string",
                "enum": [s.value for s in WorkflowStage],
            },
            "notes": {"type": "string"},
        },
        "required": ["client_id", "new_stage"],
    },
)
async def update_workflow_stage(
    client_id: str, new_stage: str, db: AsyncSession, notes: str = ""
) -> dict:
    result = await db.execute(
        select(WorkflowState).where(WorkflowState.client_id == client_id)
    )
    ws = result.scalar_one_or_none()
    if not ws:
        return {"error": f"No workflow state for client {client_id}"}
    try:
        ws.transition(WorkflowStage(new_stage), notes=notes)
        await db.flush()
        return {
            "status": "transitioned",
            "client_id": client_id,
            "new_stage": new_stage,
            "pending_approval": ws.pending_approval,
        }
    except ValueError as exc:
        return {"error": str(exc)}


# ── Campaign tools ────────────────────────────────────────────────────────────

@tool_registry.register(
    name="save_campaign",
    description="Persist a new campaign/strategy for a client.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "name": {"type": "string"},
            "objective": {"type": "string"},
            "target_platforms": {"type": "array", "items": {"type": "string"}},
            "content_pillars": {
                "type": "array",
                "items": {"type": "object"},
                "description": "List of content pillar dicts",
            },
            "hashtag_clusters": {"type": "object"},
            "posting_schedule": {"type": "object"},
            "strategy_notes": {"type": "string"},
            "competitor_analysis": {"type": "string"},
            "competitor_handles": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["client_id", "name", "objective", "target_platforms", "content_pillars"],
    },
)
async def save_campaign(client_id: str, db: AsyncSession, **kwargs: Any) -> dict:
    campaign = Campaign(
        id=str(uuid.uuid4()),
        client_id=client_id,
        status="draft",
        **kwargs,
    )
    db.add(campaign)
    await db.flush()
    return {"campaign_id": campaign.id, "status": "saved", "name": kwargs.get("name")}


@tool_registry.register(
    name="get_campaign",
    description="Retrieve the active campaign for a client.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "campaign_id": {"type": "string", "description": "Optional specific campaign ID"},
        },
        "required": ["client_id"],
    },
)
async def get_campaign(client_id: str, db: AsyncSession, campaign_id: Optional[str] = None) -> dict:
    stmt = select(Campaign).where(Campaign.client_id == client_id)
    if campaign_id:
        stmt = stmt.where(Campaign.id == campaign_id)
    else:
        stmt = stmt.order_by(Campaign.created_at.desc())
    result = await db.execute(stmt)
    campaign = result.scalars().first()
    if not campaign:
        return {"error": "No campaign found"}
    return campaign.to_context_dict()


# ── Content tools ─────────────────────────────────────────────────────────────

@tool_registry.register(
    name="create_content_item",
    description="Save a single content item (social media post) to the database.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "campaign_id": {"type": "string"},
            "platform": {"type": "string"},
            "content_type": {"type": "string"},
            "scheduled_date": {"type": "string", "description": "ISO 8601 datetime"},
            "content_pillar": {"type": "string"},
            "hook": {"type": "string"},
            "caption": {"type": "string"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "cta": {"type": "string"},
            "visual_brief": {"type": "string"},
        },
        "required": ["client_id", "platform", "caption"],
    },
)
async def create_content_item(
    client_id: str, platform: str, caption: str, db: AsyncSession, **kwargs: Any
) -> dict:
    scheduled_raw = kwargs.pop("scheduled_date", None)
    scheduled_dt = datetime.fromisoformat(scheduled_raw) if scheduled_raw else None
    item = ContentItem(
        id=str(uuid.uuid4()),
        client_id=client_id,
        platform=platform,
        caption=caption,
        scheduled_date=scheduled_dt,
        status="draft",
        **kwargs,
    )
    db.add(item)
    await db.flush()
    return {"content_item_id": item.id, "status": "created", "platform": platform}


@tool_registry.register(
    name="bulk_create_content_items",
    description="Save a batch of content items at once.",
    input_schema={
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {"type": "object"},
                "description": "List of content item dicts (same fields as create_content_item)",
            },
        },
        "required": ["items"],
    },
)
async def bulk_create_content_items(items: list[dict], db: AsyncSession) -> dict:
    created_ids = []
    for item_data in items:
        scheduled_raw = item_data.pop("scheduled_date", None)
        scheduled_dt = datetime.fromisoformat(scheduled_raw) if scheduled_raw else None
        item = ContentItem(
            id=str(uuid.uuid4()),
            scheduled_date=scheduled_dt,
            status="draft",
            **item_data,
        )
        db.add(item)
        created_ids.append(item.id)
    await db.flush()
    return {"created_count": len(created_ids), "item_ids": created_ids}


@tool_registry.register(
    name="list_content_items",
    description="List content items for a client, optionally filtered by status or platform.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "status_filter": {"type": "string"},
            "platform_filter": {"type": "string"},
        },
        "required": ["client_id"],
    },
)
async def list_content_items(
    client_id: str,
    db: AsyncSession,
    status_filter: Optional[str] = None,
    platform_filter: Optional[str] = None,
) -> list[dict]:
    stmt = select(ContentItem).where(ContentItem.client_id == client_id)
    if status_filter:
        stmt = stmt.where(ContentItem.status == status_filter)
    if platform_filter:
        stmt = stmt.where(ContentItem.platform == platform_filter)
    stmt = stmt.order_by(ContentItem.scheduled_date)
    result = await db.execute(stmt)
    return [item.to_calendar_row() for item in result.scalars().all()]


@tool_registry.register(
    name="approve_content_batch",
    description="Mark all draft content items for a client as approved.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "campaign_id": {"type": "string"},
        },
        "required": ["client_id"],
    },
)
async def approve_content_batch(
    client_id: str, db: AsyncSession, campaign_id: Optional[str] = None
) -> dict:
    stmt = (
        select(ContentItem)
        .where(ContentItem.client_id == client_id)
        .where(ContentItem.status == "draft")
    )
    if campaign_id:
        stmt = stmt.where(ContentItem.campaign_id == campaign_id)
    result = await db.execute(stmt)
    items = result.scalars().all()
    now = datetime.utcnow()
    for item in items:
        item.status = "approved"
        item.approved_at = now
    await db.flush()
    return {"approved_count": len(items), "client_id": client_id}


# ── SOP tools ─────────────────────────────────────────────────────────────────

@tool_registry.register(
    name="create_sop",
    description="Create and persist a Standard Operating Procedure.",
    input_schema={
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "category": {"type": "string"},
            "trigger": {"type": "string"},
            "steps": {"type": "array", "items": {"type": "object"}},
            "notes": {"type": "string"},
            "client_id": {"type": "string", "description": "Leave empty for agency-wide SOP"},
            "version": {"type": "string"},
        },
        "required": ["title", "category", "trigger", "steps"],
    },
)
async def create_sop(db: AsyncSession, **kwargs: Any) -> dict:
    sop = SOP(id=str(uuid.uuid4()), status="draft", **kwargs)
    db.add(sop)
    await db.flush()
    return {"sop_id": sop.id, "status": "created", "title": kwargs.get("title")}


@tool_registry.register(
    name="list_sops",
    description="List all SOPs, optionally filtered by category.",
    input_schema={
        "type": "object",
        "properties": {
            "category": {"type": "string"},
            "client_id": {"type": "string"},
        },
    },
)
async def list_sops(
    db: AsyncSession,
    category: Optional[str] = None,
    client_id: Optional[str] = None,
) -> list[dict]:
    stmt = select(SOP)
    if category:
        stmt = stmt.where(SOP.category == category)
    if client_id:
        stmt = stmt.where(SOP.client_id == client_id)
    result = await db.execute(stmt)
    return [
        {"id": s.id, "title": s.title, "category": s.category, "version": s.version, "status": s.status}
        for s in result.scalars().all()
    ]


# ── Metrics tools ─────────────────────────────────────────────────────────────

@tool_registry.register(
    name="save_metrics_snapshot",
    description="Save a performance metrics snapshot for a client on a platform.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "platform": {"type": "string"},
            "reporting_period_start": {"type": "string", "description": "YYYY-MM-DD"},
            "reporting_period_end": {"type": "string", "description": "YYYY-MM-DD"},
            "followers_start": {"type": "integer"},
            "followers_end": {"type": "integer"},
            "total_posts": {"type": "integer"},
            "avg_engagement_rate": {"type": "number"},
            "total_impressions": {"type": "integer"},
            "total_reach": {"type": "integer"},
            "total_likes": {"type": "integer"},
            "total_comments": {"type": "integer"},
            "total_shares": {"type": "integer"},
            "total_saves": {"type": "integer"},
            "link_clicks": {"type": "integer"},
            "profile_visits": {"type": "integer"},
        },
        "required": [
            "client_id", "platform", "reporting_period_start",
            "reporting_period_end", "followers_start", "followers_end",
        ],
    },
)
async def save_metrics_snapshot(
    client_id: str,
    platform: str,
    reporting_period_start: str,
    reporting_period_end: str,
    followers_start: int,
    followers_end: int,
    db: AsyncSession,
    **kwargs: Any,
) -> dict:
    from datetime import date as date_type
    growth_pct = (
        ((followers_end - followers_start) / followers_start * 100)
        if followers_start > 0 else 0.0
    )
    snapshot = MetricsSnapshot(
        id=str(uuid.uuid4()),
        client_id=client_id,
        platform=platform,
        reporting_period_start=date_type.fromisoformat(reporting_period_start),
        reporting_period_end=date_type.fromisoformat(reporting_period_end),
        followers_start=followers_start,
        followers_end=followers_end,
        follower_growth_pct=round(growth_pct, 2),
        **kwargs,
    )
    db.add(snapshot)
    await db.flush()
    return {
        "snapshot_id": snapshot.id,
        "platform": platform,
        "follower_growth_pct": snapshot.follower_growth_pct,
        "summary": snapshot.growth_summary(),
    }


@tool_registry.register(
    name="get_metrics_history",
    description="Retrieve recent metrics snapshots for a client.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "platform": {"type": "string", "description": "Filter by platform"},
            "limit": {"type": "integer", "description": "Number of recent snapshots (default 6)"},
        },
        "required": ["client_id"],
    },
)
async def get_metrics_history(
    client_id: str,
    db: AsyncSession,
    platform: Optional[str] = None,
    limit: int = 6,
) -> list[dict]:
    stmt = (
        select(MetricsSnapshot)
        .where(MetricsSnapshot.client_id == client_id)
        .order_by(MetricsSnapshot.recorded_at.desc())
        .limit(limit)
    )
    if platform:
        stmt = stmt.where(MetricsSnapshot.platform == platform)
    result = await db.execute(stmt)
    snapshots = result.scalars().all()
    return [
        {
            "id": s.id,
            "platform": s.platform,
            "period": f"{s.reporting_period_start} → {s.reporting_period_end}",
            "summary": s.growth_summary(),
            "avg_engagement_rate": s.avg_engagement_rate,
            "total_impressions": s.total_impressions,
        }
        for s in snapshots
    ]
