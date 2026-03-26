"""SOP — Standard Operating Procedure model."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from silo.db.engine import Base


class SOP(Base):
    __tablename__ = "sops"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    # None = agency-wide SOP; set = client-specific
    client_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("client_profiles.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    title: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100))  # Onboarding, Content Approval, Reporting…
    version: Mapped[str] = mapped_column(String(20), default="1.0")
    trigger: Mapped[str] = mapped_column(Text)  # "When a new client signs…"

    # List of step dicts: [{step_number, title, description, responsible_role,
    #                        tools_required, estimated_time_minutes, checklist}]
    steps: Mapped[list] = mapped_column(JSON, default=list)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="draft")

    # Notion page ID once published
    notion_page_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    def to_markdown(self) -> str:
        """Render the SOP as a Markdown document."""
        scope = f"Client-specific" if self.client_id else "Agency-wide"
        lines = [
            f"# {self.title}",
            f"",
            f"**Category:** {self.category}  ",
            f"**Version:** {self.version}  ",
            f"**Scope:** {scope}  ",
            f"**Trigger:** {self.trigger}",
            f"",
            f"---",
            f"",
        ]
        for step in self.steps:
            lines += [
                f"## Step {step.get('step_number', '?')}: {step.get('title', '')}",
                f"",
                f"**Role:** {step.get('responsible_role', 'N/A')}  ",
                f"**Estimated time:** {step.get('estimated_time_minutes', '?')} min  ",
                f"**Tools:** {', '.join(step.get('tools_required', []))}",
                f"",
                step.get("description", ""),
                f"",
            ]
            checklist = step.get("checklist", [])
            if checklist:
                lines.append("**Checklist:**")
                for item in checklist:
                    lines.append(f"- [ ] {item}")
                lines.append("")
        if self.notes:
            lines += ["---", "", f"**Notes:** {self.notes}"]
        return "\n".join(lines)


class SOPStep:
    """Value object for building SOP steps."""
    def __init__(
        self,
        step_number: int,
        title: str,
        description: str,
        responsible_role: str,
        tools_required: list[str],
        estimated_time_minutes: int,
        checklist: list[str],
    ) -> None:
        self.step_number = step_number
        self.title = title
        self.description = description
        self.responsible_role = responsible_role
        self.tools_required = tools_required
        self.estimated_time_minutes = estimated_time_minutes
        self.checklist = checklist

    def to_dict(self) -> dict:
        return {
            "step_number": self.step_number,
            "title": self.title,
            "description": self.description,
            "responsible_role": self.responsible_role,
            "tools_required": self.tools_required,
            "estimated_time_minutes": self.estimated_time_minutes,
            "checklist": self.checklist,
        }
