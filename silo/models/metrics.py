"""MetricsSnapshot — periodic performance snapshot for a client on one platform."""

import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from silo.db.engine import Base


class MetricsSnapshot(Base):
    __tablename__ = "metrics_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("client_profiles.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    platform: Mapped[str] = mapped_column(String(50))
    reporting_period_start: Mapped[date] = mapped_column(Date)
    reporting_period_end: Mapped[date] = mapped_column(Date)

    # ── Growth ────────────────────────────────────────────────────────────────
    followers_start: Mapped[int] = mapped_column(Integer, default=0)
    followers_end: Mapped[int] = mapped_column(Integer, default=0)
    follower_growth_pct: Mapped[float] = mapped_column(Float, default=0.0)

    # ── Engagement ────────────────────────────────────────────────────────────
    total_posts: Mapped[int] = mapped_column(Integer, default=0)
    avg_engagement_rate: Mapped[float] = mapped_column(Float, default=0.0)
    total_impressions: Mapped[int] = mapped_column(Integer, default=0)
    total_reach: Mapped[int] = mapped_column(Integer, default=0)
    total_likes: Mapped[int] = mapped_column(Integer, default=0)
    total_comments: Mapped[int] = mapped_column(Integer, default=0)
    total_shares: Mapped[int] = mapped_column(Integer, default=0)
    total_saves: Mapped[int] = mapped_column(Integer, default=0)

    # ── Business ──────────────────────────────────────────────────────────────
    link_clicks: Mapped[int] = mapped_column(Integer, default=0)
    profile_visits: Mapped[int] = mapped_column(Integer, default=0)
    website_traffic_from_social: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # ── Top/bottom performers ─────────────────────────────────────────────────
    best_performing_post_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("content_items.id"), nullable=True
    )
    worst_performing_post_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("content_items.id"), nullable=True
    )

    def growth_summary(self) -> str:
        delta = self.followers_end - self.followers_start
        sign = "+" if delta >= 0 else ""
        return (
            f"{self.platform.title()} | "
            f"Followers: {self.followers_end:,} ({sign}{delta:,}, {sign}{self.follower_growth_pct:.1f}%) | "
            f"Avg. engagement: {self.avg_engagement_rate:.2f}% | "
            f"Impressions: {self.total_impressions:,}"
        )
