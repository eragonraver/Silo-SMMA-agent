"""WorkflowState — tracks where each client sits in the agency pipeline."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from silo.db.engine import Base


class WorkflowStage(str, Enum):
    ONBOARDING = "onboarding"
    STRATEGY_PENDING = "strategy_pending"
    STRATEGY_REVIEW = "strategy_review"  # HITL gate
    CONTENT_CREATION = "content_creation"
    CONTENT_REVIEW = "content_review"  # HITL gate
    SOP_CREATION = "sop_creation"
    ACTIVE = "active"
    REPORTING = "reporting"
    CHURNED = "churned"


# Valid stage transitions
STAGE_TRANSITIONS: dict[WorkflowStage, list[WorkflowStage]] = {
    WorkflowStage.ONBOARDING: [WorkflowStage.STRATEGY_PENDING],
    WorkflowStage.STRATEGY_PENDING: [WorkflowStage.STRATEGY_REVIEW],
    WorkflowStage.STRATEGY_REVIEW: [
        WorkflowStage.CONTENT_CREATION,   # approved
        WorkflowStage.STRATEGY_PENDING,    # rejected → redo
    ],
    WorkflowStage.CONTENT_CREATION: [WorkflowStage.CONTENT_REVIEW],
    WorkflowStage.CONTENT_REVIEW: [
        WorkflowStage.SOP_CREATION,        # approved
        WorkflowStage.CONTENT_CREATION,    # rejected → redo
    ],
    WorkflowStage.SOP_CREATION: [WorkflowStage.ACTIVE],
    WorkflowStage.ACTIVE: [WorkflowStage.REPORTING, WorkflowStage.CHURNED],
    WorkflowStage.REPORTING: [WorkflowStage.ACTIVE],
    WorkflowStage.CHURNED: [],
}


class WorkflowState(Base):
    __tablename__ = "workflow_states"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("client_profiles.id"), unique=True)
    current_stage: Mapped[str] = mapped_column(String(50), default=WorkflowStage.ONBOARDING)
    previous_stage: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    stage_entered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    pending_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_requested_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    approval_feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Append-only JSON log of all transitions: [{stage, entered_at, exited_at, approved_by}]
    history: Mapped[list] = mapped_column(JSON, default=list)

    def can_transition_to(self, new_stage: WorkflowStage) -> bool:
        current = WorkflowStage(self.current_stage)
        return new_stage in STAGE_TRANSITIONS.get(current, [])

    def transition(self, new_stage: WorkflowStage, notes: str = "") -> None:
        """Advance the state machine to new_stage."""
        if not self.can_transition_to(new_stage):
            raise ValueError(
                f"Invalid transition: {self.current_stage} → {new_stage}"
            )
        now = datetime.utcnow()
        # Record exit of current stage
        entry = {
            "stage": self.current_stage,
            "entered_at": self.stage_entered_at.isoformat(),
            "exited_at": now.isoformat(),
            "notes": notes,
        }
        history = list(self.history or [])
        history.append(entry)
        self.history = history
        self.previous_stage = self.current_stage
        self.current_stage = new_stage
        self.stage_entered_at = now
        self.pending_approval = new_stage in (
            WorkflowStage.STRATEGY_REVIEW,
            WorkflowStage.CONTENT_REVIEW,
        )
        if not self.pending_approval:
            self.approval_requested_at = None
            self.approval_feedback = None
