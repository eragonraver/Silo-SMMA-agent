"""ClientProfile — the central record for every client in the agency."""

import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from silo.db.engine import Base


class ClientProfile(Base):
    __tablename__ = "client_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # ── Business identity ────────────────────────────────────────────────────
    business_name: Mapped[str] = mapped_column(String(200))
    industry: Mapped[str] = mapped_column(String(100))
    niche: Mapped[str] = mapped_column(String(300))
    target_audience: Mapped[str] = mapped_column(Text)
    brand_voice: Mapped[str] = mapped_column(Text)
    usp: Mapped[str] = mapped_column(Text)  # Unique selling proposition
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # ── Contact ──────────────────────────────────────────────────────────────
    primary_contact_name: Mapped[str] = mapped_column(String(200))
    primary_contact_email: Mapped[str] = mapped_column(String(320))
    timezone: Mapped[str] = mapped_column(String(100), default="UTC")

    # ── Social presence (JSON fields) ────────────────────────────────────────
    # e.g. ["instagram", "tiktok", "linkedin"]
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    # e.g. {"instagram": "@handle", "tiktok": "@handle"}
    existing_handles: Mapped[dict] = mapped_column(JSON, default=dict)
    # e.g. {"instagram": 4200, "tiktok": 8100}
    follower_counts: Mapped[dict] = mapped_column(JSON, default=dict)
    # Competitor handles to monitor
    competitors: Mapped[list] = mapped_column(JSON, default=list)

    # ── Contract ─────────────────────────────────────────────────────────────
    service_tier: Mapped[str] = mapped_column(String(50), default="growth")
    monthly_post_count: Mapped[int] = mapped_column(Integer, default=20)
    contract_start: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    contract_end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ── Goals ────────────────────────────────────────────────────────────────
    primary_goal: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    secondary_goals: Mapped[list] = mapped_column(JSON, default=list)

    # ── Notes ────────────────────────────────────────────────────────────────
    internal_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── Notion integration ────────────────────────────────────────────────────
    notion_page_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    notion_weekly_plans_db_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    # ── Workflow FK ──────────────────────────────────────────────────────────
    workflow_state: Mapped[Optional["WorkflowState"]] = relationship(  # type: ignore[name-defined]
        "WorkflowState",
        foreign_keys="WorkflowState.client_id",
        uselist=False,
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<ClientProfile {self.business_name!r} ({self.id[:8]})>"

    def to_context_dict(self) -> dict:
        """Return a dict safe to inject into agent prompts."""
        return {
            "id": self.id,
            "business_name": self.business_name,
            "industry": self.industry,
            "niche": self.niche,
            "target_audience": self.target_audience,
            "brand_voice": self.brand_voice,
            "usp": self.usp,
            "platforms": self.platforms,
            "existing_handles": self.existing_handles,
            "follower_counts": self.follower_counts,
            "competitors": self.competitors,
            "service_tier": self.service_tier,
            "monthly_post_count": self.monthly_post_count,
            "primary_goal": self.primary_goal,
        }
