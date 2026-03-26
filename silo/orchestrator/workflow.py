"""WorkflowEngine — drives the client pipeline state machine."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from silo.models.workflow_state import WorkflowState, WorkflowStage
from silo.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowEngine:
    """Manages stage transitions for a single client's pipeline."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_state(self, client_id: str) -> WorkflowState | None:
        result = await self.db.execute(
            select(WorkflowState).where(WorkflowState.client_id == client_id)
        )
        return result.scalar_one_or_none()

    async def get_stage(self, client_id: str) -> str:
        state = await self.get_state(client_id)
        if not state:
            raise ValueError(f"No workflow state found for client {client_id}")
        return state.current_stage

    async def advance(self, client_id: str, new_stage: WorkflowStage, notes: str = "") -> dict:
        """Transition client to new_stage. Raises ValueError if transition is invalid."""
        state = await self.get_state(client_id)
        if not state:
            raise ValueError(f"No workflow state for client {client_id}")

        old_stage = state.current_stage
        state.transition(new_stage, notes=notes)
        await self.db.flush()

        logger.info(
            "workflow_advanced",
            client_id=client_id,
            from_stage=old_stage,
            to_stage=new_stage.value,
            pending_approval=state.pending_approval,
        )
        return {
            "client_id": client_id,
            "from_stage": old_stage,
            "to_stage": new_stage.value,
            "pending_approval": state.pending_approval,
        }

    async def record_approval(self, client_id: str, feedback: str = "") -> None:
        """Clear the pending_approval flag after human approves."""
        state = await self.get_state(client_id)
        if not state:
            return
        state.pending_approval = False
        state.approval_feedback = None
        await self.db.flush()

    async def record_rejection(self, client_id: str, feedback: str) -> None:
        """Store rejection feedback so the agent can use it on retry."""
        state = await self.get_state(client_id)
        if not state:
            return
        state.approval_feedback = feedback
        await self.db.flush()

    def get_stage_display(self, stage: str) -> str:
        """Human-readable stage label."""
        labels = {
            "onboarding":        "Onboarding",
            "strategy_pending":  "Strategy — In Progress",
            "strategy_review":   "Strategy — Awaiting Approval ⏳",
            "content_creation":  "Content — In Progress",
            "content_review":    "Content — Awaiting Approval ⏳",
            "sop_creation":      "SOP Creation",
            "active":            "Active ✅",
            "reporting":         "Reporting",
            "churned":           "Churned",
        }
        return labels.get(stage, stage)
