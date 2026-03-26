"""Notion integration — writes agency outputs into the existing Unrivaled Agency workspace.

All writes go to the EXISTING Notion structure:
  - Client pages live under: 🏢 Unrivaled Agency HQ
  - Client Roster DB: 8e8239ef-5c80-4d55-a75c-9e2bd15c0966
  - Weekly Content Plans DB: per-client (stored in ClientProfile.notion_weekly_plans_db_id)
  - Deliverables: written as subpages under each client's existing page
"""

from __future__ import annotations

import json
from typing import Any, Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from silo.utils.config import settings
from silo.utils.logging import get_logger
from silo.utils.retry import http_retry
from silo.tools.registry import tool_registry

logger = get_logger(__name__)

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

# ── Known workspace IDs (Unrivaled Agency HQ) ────────────────────────────────
HQ_PAGE_ID = "32cbfc7e-fd66-8136-ba99-c80c690e87b8"
CLIENT_ROSTER_DB_ID = "8e8239ef-5c80-4d55-a75c-9e2bd15c0966"
CLIENT_ROSTER_COLLECTION_ID = "545ad05d-a6bb-46b9-9b1e-567889debd1d"


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.notion_api_key}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


@http_retry
async def _notion_get(path: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(f"{NOTION_API_BASE}{path}", headers=_headers())
        resp.raise_for_status()
        return resp.json()


@http_retry
async def _notion_post(path: str, payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{NOTION_API_BASE}{path}", headers=_headers(), json=payload
        )
        resp.raise_for_status()
        return resp.json()


@http_retry
async def _notion_patch(path: str, payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.patch(
            f"{NOTION_API_BASE}{path}", headers=_headers(), json=payload
        )
        resp.raise_for_status()
        return resp.json()


def _rich_text(text: str) -> list[dict]:
    """Helper: wrap plain text into Notion rich_text format."""
    return [{"type": "text", "text": {"content": text[:2000]}}]


def _heading(text: str, level: int = 2) -> dict:
    key = f"heading_{level}"
    return {
        "object": "block",
        "type": key,
        key: {"rich_text": _rich_text(text)},
    }


def _paragraph(text: str) -> dict:
    return {
        "object": "block",
        "type": "paragraph",
        "paragraph": {"rich_text": _rich_text(text)},
    }


def _divider() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}


async def _get_client_notion_page_id(client_id: str, db: AsyncSession) -> Optional[str]:
    """Look up the client's Notion page ID from our local database."""
    from silo.models.client import ClientProfile
    result = await db.execute(
        select(ClientProfile).where(ClientProfile.id == client_id)
    )
    client = result.scalar_one_or_none()
    if not client:
        return None
    # notion_page_id is stored in internal_notes as JSON for now
    # (model already has notion_page_id field added in config update step)
    return getattr(client, "notion_page_id", None)


# ── Tool: Create new client page ──────────────────────────────────────────────

@tool_registry.register(
    name="notion_create_client_page",
    description=(
        "Create a new client page under Unrivaled Agency HQ in Notion. "
        "Use only for brand-new clients not yet in Notion."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "business_name": {"type": "string"},
            "niche": {"type": "string"},
            "services": {"type": "array", "items": {"type": "string"}},
            "budget_tier": {"type": "string"},
            "platforms": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["client_id", "business_name", "niche"],
    },
)
async def notion_create_client_page(
    client_id: str,
    business_name: str,
    niche: str,
    db: AsyncSession,
    services: list[str] | None = None,
    budget_tier: str = "TBD",
    platforms: list[str] | None = None,
) -> dict:
    services_str = ", ".join(services or []) or "TBD"
    platforms_str = ", ".join(platforms or []) or "TBD"

    blocks = [
        _heading("Brand Overview", 1),
        _paragraph(f"**Niche:** {niche}"),
        _paragraph(f"**Services:** {services_str}"),
        _paragraph(f"**Budget:** {budget_tier}"),
        _paragraph(f"**Platforms:** {platforms_str}"),
        _divider(),
        _heading("Deliverables", 1),
        _heading("Ad Copy", 2),
        _paragraph("Saved deliverables from Agency Ops will appear here."),
        _heading("Email Flows", 2),
        _paragraph("Saved deliverables from Agency Ops will appear here."),
        _heading("Reporting", 2),
        _paragraph("Monthly reports stored here."),
        _heading("Proposals", 2),
        _paragraph("Client proposals stored here."),
        _divider(),
        _heading("Client Memory", 1),
        _paragraph("To be populated during onboarding."),
    ]

    payload = {
        "parent": {"page_id": HQ_PAGE_ID},
        "icon": {"type": "emoji", "emoji": "👤"},
        "properties": {
            "title": {"title": _rich_text(f"👤 {business_name}")},
        },
        "children": blocks,
    }

    result = await _notion_post("/pages", payload)
    notion_page_id = result["id"]

    # Store the notion_page_id in the local DB
    from silo.models.client import ClientProfile
    db_result = await db.execute(
        select(ClientProfile).where(ClientProfile.id == client_id)
    )
    client = db_result.scalar_one_or_none()
    if client:
        client.notion_page_id = notion_page_id
        await db.flush()

    logger.info("notion_client_page_created", client=business_name, page_id=notion_page_id)
    return {
        "status": "created",
        "notion_page_id": notion_page_id,
        "url": result.get("url", ""),
        "business_name": business_name,
    }


# ── Tool: Update brand voice & audience profile ───────────────────────────────

@tool_registry.register(
    name="notion_update_client_page",
    description=(
        "Update a client's Notion page with Brand Tone & Voice and Audience Profile details. "
        "Appends a formatted section to the client's existing page."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "brand_voice": {
                "type": "object",
                "description": "Keys: tonal_archetype, core_beliefs, language_style, anti_voice, example_phrases",
            },
            "audience_profile": {
                "type": "object",
                "description": "Keys: demographics, psychographics, pain_points, buying_triggers",
            },
        },
        "required": ["client_id"],
    },
)
async def notion_update_client_page(
    client_id: str,
    db: AsyncSession,
    brand_voice: dict | None = None,
    audience_profile: dict | None = None,
) -> dict:
    page_id = await _get_client_notion_page_id(client_id, db)
    if not page_id:
        return {"error": f"No Notion page ID found for client {client_id}. Run notion_create_client_page first."}

    blocks: list[dict] = [_divider(), _heading("Brand Tone & Voice (Updated)", 2)]

    if brand_voice:
        for key, label in [
            ("tonal_archetype", "Tonal Archetype"),
            ("core_beliefs", "Core Beliefs"),
            ("language_style", "Language Style"),
            ("anti_voice", "Anti-Voice"),
            ("example_phrases", "Example Phrases"),
        ]:
            val = brand_voice.get(key, "TBD")
            if isinstance(val, list):
                val = " | ".join(val)
            blocks.append(_paragraph(f"**{label}:** {val}"))

    if audience_profile:
        blocks += [_divider(), _heading("Audience Profile (Updated)", 2)]
        for key, label in [
            ("demographics", "Demographics"),
            ("psychographics", "Psychographics"),
            ("pain_points", "Pain Points"),
            ("buying_triggers", "Buying Triggers"),
        ]:
            val = audience_profile.get(key, "TBD")
            if isinstance(val, list):
                val = " | ".join(val)
            blocks.append(_paragraph(f"**{label}:** {val}"))

    await _notion_patch(f"/blocks/{page_id}/children", {"children": blocks})

    logger.info("notion_client_page_updated", client_id=client_id)
    return {"status": "updated", "client_id": client_id, "sections": ["brand_voice", "audience_profile"]}


# ── Tool: Update onboarding status checklist ──────────────────────────────────

@tool_registry.register(
    name="notion_update_onboarding_status",
    description="Append an onboarding status update note to the client's Notion page.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "document": {"type": "string", "description": "Name of the onboarding document completed"},
            "status": {"type": "string", "enum": ["Complete", "In Progress", "Not started"]},
        },
        "required": ["client_id", "document", "status"],
    },
)
async def notion_update_onboarding_status(
    client_id: str, document: str, status: str, db: AsyncSession
) -> dict:
    page_id = await _get_client_notion_page_id(client_id, db)
    if not page_id:
        return {"error": f"No Notion page ID for client {client_id}"}

    blocks = [_paragraph(f"✅ **{document}** — {status}")]
    await _notion_patch(f"/blocks/{page_id}/children", {"children": blocks})
    return {"status": "updated", "document": document, "completion_status": status}


# ── Tool: Update Client Roster record ─────────────────────────────────────────

@tool_registry.register(
    name="notion_update_client_roster",
    description="Update a client's record in the Client Roster Notion database (pipeline stage, status).",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "pipeline_stage": {
                "type": "string",
                "description": "One of: Not Started, S1 - Context Intake, S2 - Apify Targets, S3 - Competitor Analysis, S4 - Brand Voice, S5 - Content Pillars, S6 - Content Calendar, S7 - Hook Library, S8 - Growth System, Complete",
            },
            "notion_status": {
                "type": "string",
                "enum": ["Not started", "In progress", "Done"],
            },
            "notes": {"type": "string"},
        },
        "required": ["client_id"],
    },
)
async def notion_update_client_roster(
    client_id: str,
    db: AsyncSession,
    pipeline_stage: Optional[str] = None,
    notion_status: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict:
    page_id = await _get_client_notion_page_id(client_id, db)
    if not page_id:
        return {"error": f"No Notion page ID for client {client_id}"}

    # Search the Client Roster database for this client's row
    search_result = await _notion_post("/databases/" + CLIENT_ROSTER_DB_ID + "/query", {
        "filter": {
            "property": "Client",
            "title": {"contains": ""},
        }
    })

    # Find the matching row by checking if the page is linked
    properties: dict[str, Any] = {}
    if pipeline_stage:
        properties["Pipeline Stage"] = {"select": {"name": pipeline_stage}}
    if notion_status:
        properties["Status"] = {"status": {"name": notion_status}}
    if notes:
        properties["Notes"] = {"rich_text": _rich_text(notes)}

    if not properties:
        return {"status": "no_changes", "client_id": client_id}

    # Try to update via page_id directly (client page IS in the roster)
    try:
        await _notion_patch(f"/pages/{page_id}", {"properties": properties})
        return {"status": "updated", "client_id": client_id, "fields": list(properties.keys())}
    except Exception as exc:
        logger.warning("notion_roster_update_skipped", error=str(exc))
        return {"status": "skipped", "reason": str(exc)}


# ── Tool: Save deliverable to client's Notion page ────────────────────────────

@tool_registry.register(
    name="notion_save_deliverable",
    description=(
        "Save a deliverable (strategy doc, SOP, report, ad copy, email flow) "
        "as a subpage under the client's Notion Deliverables section."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "section": {
                "type": "string",
                "enum": ["Ad Copy", "Email Flows", "Reporting", "Proposals", "Strategy", "SOPs"],
                "description": "Which section under Deliverables to save to",
            },
            "title": {"type": "string", "description": "Title of the document"},
            "content": {"type": "string", "description": "Full Markdown content of the document"},
        },
        "required": ["client_id", "section", "title", "content"],
    },
)
async def notion_save_deliverable(
    client_id: str,
    section: str,
    title: str,
    content: str,
    db: AsyncSession,
) -> dict:
    page_id = await _get_client_notion_page_id(client_id, db)
    if not page_id:
        return {"error": f"No Notion page ID for client {client_id}"}

    # Build content blocks from the Markdown text (chunk into paragraphs)
    blocks: list[dict] = []
    for line in content.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            blocks.append(_heading(line[3:], 2))
        elif line.startswith("# "):
            blocks.append(_heading(line[2:], 1))
        elif line.startswith("### "):
            blocks.append(_heading(line[4:], 3))
        elif line.startswith("- [ ] "):
            blocks.append({
                "object": "block",
                "type": "to_do",
                "to_do": {"rich_text": _rich_text(line[6:]), "checked": False},
            })
        elif line.startswith("- "):
            blocks.append({
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": _rich_text(line[2:])},
            })
        else:
            blocks.append(_paragraph(line))

    # Create the subpage under the client page
    payload = {
        "parent": {"page_id": page_id},
        "icon": {"type": "emoji", "emoji": _section_emoji(section)},
        "properties": {
            "title": {"title": _rich_text(f"{section}: {title}")},
        },
        "children": blocks[:100],  # Notion limit: 100 blocks per request
    }

    result = await _notion_post("/pages", payload)
    subpage_id = result["id"]
    logger.info("notion_deliverable_saved", client_id=client_id, section=section, title=title)

    return {
        "status": "saved",
        "client_id": client_id,
        "section": section,
        "title": title,
        "notion_page_id": subpage_id,
        "url": result.get("url", ""),
    }


def _section_emoji(section: str) -> str:
    return {
        "Ad Copy": "📣",
        "Email Flows": "📧",
        "Reporting": "📊",
        "Proposals": "📋",
        "Strategy": "🎯",
        "SOPs": "📝",
    }.get(section, "📄")


# ── Tool: Add single content post to Weekly Content Plans ─────────────────────

@tool_registry.register(
    name="notion_add_content_post",
    description=(
        "Add a single post to the client's Weekly Content Plans database in Notion. "
        "Requires the client to have a notion_weekly_plans_db_id stored."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "post_title": {"type": "string"},
            "format": {
                "type": "string",
                "enum": ["Reel", "Carousel", "Static Image", "Story", "UGC", "Live"],
            },
            "pillar": {
                "type": "string",
                "enum": ["Education", "Authority", "Social Proof", "Engagement", "Promotion"],
            },
            "day": {
                "type": "string",
                "enum": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            },
            "week": {
                "type": "string",
                "enum": ["Week 1", "Week 2", "Week 3", "Week 4", "Week 5"],
            },
            "publish_date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
            "hook": {"type": "string", "description": "Opening line / first 3 seconds"},
            "caption_notes": {"type": "string", "description": "Full caption text"},
        },
        "required": ["client_id", "post_title", "format", "pillar", "day", "week"],
    },
)
async def notion_add_content_post(
    client_id: str,
    post_title: str,
    format: str,
    pillar: str,
    day: str,
    week: str,
    db: AsyncSession,
    publish_date: Optional[str] = None,
    hook: str = "",
    caption_notes: str = "",
) -> dict:
    from silo.models.client import ClientProfile
    result = await db.execute(select(ClientProfile).where(ClientProfile.id == client_id))
    client = result.scalar_one_or_none()
    if not client:
        return {"error": f"Client {client_id} not found"}

    db_id = getattr(client, "notion_weekly_plans_db_id", None)
    if not db_id:
        return {
            "error": (
                "No notion_weekly_plans_db_id on this client. "
                "Set it via update_client_profile first."
            )
        }

    properties: dict[str, Any] = {
        "Post Title": {"title": _rich_text(post_title)},
        "Format": {"select": {"name": format}},
        "Pillar": {"select": {"name": pillar}},
        "Day": {"select": {"name": day}},
        "Week": {"select": {"name": week}},
        "Hook": {"rich_text": _rich_text(hook)},
        "Caption Notes": {"rich_text": _rich_text(caption_notes[:2000])},
        "Status": {"status": {"name": "Not started"}},
    }
    if publish_date:
        properties["Publish Date"] = {"date": {"start": publish_date}}

    payload = {
        "parent": {"database_id": db_id},
        "properties": properties,
    }

    resp = await _notion_post("/pages", payload)
    return {
        "status": "added",
        "post_title": post_title,
        "notion_page_id": resp["id"],
        "week": week,
        "day": day,
    }


# ── Tool: Bulk add content posts ──────────────────────────────────────────────

@tool_registry.register(
    name="notion_bulk_add_content_posts",
    description="Add a batch of posts to the client's Weekly Content Plans database in Notion.",
    input_schema={
        "type": "object",
        "properties": {
            "client_id": {"type": "string"},
            "posts": {
                "type": "array",
                "items": {"type": "object"},
                "description": "List of post dicts (same fields as notion_add_content_post)",
            },
        },
        "required": ["client_id", "posts"],
    },
)
async def notion_bulk_add_content_posts(
    client_id: str, posts: list[dict], db: AsyncSession
) -> dict:
    added = []
    errors = []
    for post in posts:
        try:
            result = await notion_add_content_post(client_id=client_id, db=db, **post)
            if "error" in result:
                errors.append(result["error"])
            else:
                added.append(result["post_title"])
        except Exception as exc:
            errors.append(f"{post.get('post_title', '?')}: {exc}")

    return {
        "added_count": len(added),
        "error_count": len(errors),
        "added_titles": added,
        "errors": errors,
    }
