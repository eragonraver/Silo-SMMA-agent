"""Campaign — the 90-day strategy document for a client."""

import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from silo.db.engine import Base


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("client_profiles.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # ── Identity ─────────────────────────────────────────────────────────────
    name: Mapped[str] = mapped_column(String(300))
    objective: Mapped[str] = mapped_column(Text)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ── Strategy ─────────────────────────────────────────────────────────────
    target_platforms: Mapped[list] = mapped_column(JSON, default=list)
    # List of ContentPillar dicts: [{name, description, post_frequency_per_week, example_topics}]
    content_pillars: Mapped[list] = mapped_column(JSON, default=list)
    competitor_handles: Mapped[list] = mapped_column(JSON, default=list)
    # e.g. {"primary": [...], "niche": [...], "community": [...]}
    hashtag_clusters: Mapped[dict] = mapped_column(JSON, default=dict)
    # e.g. {"monday": ["09:00", "18:00"], "wednesday": ["12:00"], ...}
    posting_schedule: Mapped[dict] = mapped_column(JSON, default=dict)
    # Additional narrative strategy notes
    strategy_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Competitor insights summary
    competitor_analysis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── Approval ─────────────────────────────────────────────────────────────
    status: Mapped[str] = mapped_column(String(50), default="draft")
    approved_by: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    rejection_feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── Relationships ─────────────────────────────────────────────────────────
    content_items: Mapped[list] = relationship(
        "ContentItem", back_populates="campaign", lazy="select"
    )

    def to_context_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "objective": self.objective,
            "target_platforms": self.target_platforms,
            "content_pillars": self.content_pillars,
            "hashtag_clusters": self.hashtag_clusters,
            "posting_schedule": self.posting_schedule,
            "strategy_notes": self.strategy_notes,
        }


class ContentPillar:
    """Value object used when building/parsing campaign content pillars."""
    def __init__(
        self,
        name: str,
        description: str,
        post_frequency_per_week: int,
        example_topics: list[str],
        platforms: list[str] | None = None,
    ) -> None:
        self.name = name
        self.description = description
        self.post_frequency_per_week = post_frequency_per_week
        self.example_topics = example_topics
        self.platforms = platforms or []

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "post_frequency_per_week": self.post_frequency_per_week,
            "example_topics": self.example_topics,
            "platforms": self.platforms,
        }
