"""ContentItem — a single scheduled social media post."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from silo.db.engine import Base


class ContentType(str, Enum):
    REEL = "reel"
    CAROUSEL = "carousel"
    STATIC_POST = "static_post"
    STORY = "story"
    LINKEDIN_POST = "linkedin_post"
    TWEET = "tweet"
    TIKTOK = "tiktok"
    YOUTUBE_SHORT = "youtube_short"


class ContentItem(Base):
    __tablename__ = "content_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("client_profiles.id"))
    campaign_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("campaigns.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # ── Scheduling ───────────────────────────────────────────────────────────
    platform: Mapped[str] = mapped_column(String(50))
    content_type: Mapped[str] = mapped_column(String(50))
    scheduled_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    content_pillar: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # ── Copy ─────────────────────────────────────────────────────────────────
    caption: Mapped[str] = mapped_column(Text)
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    cta: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Brief for the designer / video editor
    visual_brief: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Hook (first line) — important for algorithm
    hook: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── Approval ─────────────────────────────────────────────────────────────
    status: Mapped[str] = mapped_column(String(50), default="draft")
    revision_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # ── Buffer integration ────────────────────────────────────────────────────
    buffer_post_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    buffer_scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # ── Post-publish metrics (filled by AnalyticsAgent) ──────────────────────
    impressions: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reach: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    engagement_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    likes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    comments: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    shares: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    saves: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    link_clicks: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # ── Relationships ─────────────────────────────────────────────────────────
    campaign: Mapped[Optional["Campaign"]] = relationship(  # type: ignore[name-defined]
        "Campaign", back_populates="content_items"
    )

    def to_calendar_row(self) -> dict:
        """Return a flat dict suitable for CSV/table export."""
        return {
            "id": self.id,
            "platform": self.platform,
            "type": self.content_type,
            "pillar": self.content_pillar,
            "date": self.scheduled_date.strftime("%Y-%m-%d") if self.scheduled_date else "",
            "time": self.scheduled_date.strftime("%H:%M") if self.scheduled_date else "",
            "hook": self.hook or "",
            "caption": self.caption,
            "hashtags": " ".join(self.hashtags),
            "cta": self.cta or "",
            "visual_brief": self.visual_brief or "",
            "status": self.status,
        }
