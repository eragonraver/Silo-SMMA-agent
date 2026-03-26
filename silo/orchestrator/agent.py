"""OrchestratorAgent — coordinates the full client pipeline end-to-end."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from silo.agents.base import AgentTask, AgentResult, BaseAgent
from silo.orchestrator.checkpoints import ApprovalGate
from silo.orchestrator.router import get_agent_class, requires_approval
from silo.orchestrator.workflow import WorkflowEngine
from silo.models.workflow_state import WorkflowStage
from silo.utils.logging import get_logger

logger = get_logger(__name__)


class OrchestratorAgent(BaseAgent):
    """Top-level coordinator — routes work to sub-agents, handles HITL gates."""

    prompt_name = "orchestrator"
    tool_names = ["get_workflow_state", "update_workflow_stage", "list_clients"]

    def __init__(self, db: AsyncSession, **kwargs) -> None:
        super().__init__(db=db, **kwargs)
        self.engine = WorkflowEngine(db)
        self.gate = ApprovalGate(db)

    async def run_client_pipeline(
        self,
        client_id: str,
        client_name: str = "Client",
        max_cycles: int = 10,
    ) -> None:
        """
        Drive a client through as many pipeline stages as possible,
        pausing at HITL gates for human approval.
        """
        for _ in range(max_cycles):
            stage = await self.engine.get_stage(client_id)
            state = await self.engine.get_state(client_id)

            # ── HITL gate: stage requires human approval ──────────────────────
            if requires_approval(stage):
                feedback = state.approval_feedback if state else None
                summary = (
                    f"{self.engine.get_stage_display(stage)} for **{client_name}**.\n"
                    f"Review the output in Notion and approve to continue.\n"
                    + (f"\nPrevious feedback: {feedback}" if feedback else "")
                )
                result = await self.gate.request_and_wait(
                    client_id=client_id,
                    stage=stage,
                    summary=summary,
                )
                if result.approved:
                    # Advance to the next stage
                    next_stage = self._next_stage_after_review(stage)
                    await self.engine.advance(client_id, next_stage, notes="Human approved")
                    continue
                else:
                    # Rejection: go back to the pending stage with feedback
                    prev_stage = self._stage_before_review(stage)
                    await self.engine.advance(client_id, prev_stage, notes=result.feedback)
                    continue

            # ── Terminal / no-op stages ───────────────────────────────────────
            if stage in (WorkflowStage.ACTIVE.value, WorkflowStage.CHURNED.value):
                self.gate.show_success(f"{client_name} is {self.engine.get_stage_display(stage)}.")
                break

            # ── Delegate to specialist agent ──────────────────────────────────
            try:
                agent_class = get_agent_class(stage)
            except ValueError:
                self.gate.show_error(f"No agent for stage '{stage}'. Stopping.")
                break

            agent = agent_class(db=self.db, client=self.client)
            self.gate.show_progress(client_name, stage, f"Running {agent_class.__name__}…")

            # Build the task prompt with feedback if available
            feedback_note = ""
            if state and state.approval_feedback:
                feedback_note = f"\n\n**Feedback from reviewer:** {state.approval_feedback}"

            task = AgentTask(
                prompt=(
                    f"Process client ID: {client_id} (name: {client_name}).\n"
                    f"Current pipeline stage: {stage}.\n"
                    f"Complete all required steps for this stage and save outputs to Notion."
                    + feedback_note
                ),
                client_id=client_id,
            )

            agent_result: AgentResult = await agent.run(task)

            if not agent_result.success:
                self.gate.show_error(
                    f"{agent_class.__name__} failed: {agent_result.error}"
                )
                break

            self.gate.show_success(f"{agent_class.__name__} completed.")

            # If the agent advanced the stage itself, the loop re-reads it next cycle.
            # If not (agent forgot), we nudge it forward to the review stage.
            new_stage = await self.engine.get_stage(client_id)
            if new_stage == stage:
                # Agent didn't advance — push to next stage automatically
                next_stage = self._next_stage(stage)
                if next_stage:
                    await self.engine.advance(client_id, next_stage)

        # end loop

    # ── Stage navigation helpers ──────────────────────────────────────────────

    @staticmethod
    def _next_stage(stage: str) -> WorkflowStage | None:
        """Return the natural next stage after a worker completes."""
        mapping = {
            WorkflowStage.ONBOARDING.value:        WorkflowStage.STRATEGY_PENDING,
            WorkflowStage.STRATEGY_PENDING.value:  WorkflowStage.STRATEGY_REVIEW,
            WorkflowStage.CONTENT_CREATION.value:  WorkflowStage.CONTENT_REVIEW,
            WorkflowStage.SOP_CREATION.value:      WorkflowStage.ACTIVE,
            WorkflowStage.REPORTING.value:         WorkflowStage.ACTIVE,
        }
        return mapping.get(stage)

    @staticmethod
    def _next_stage_after_review(review_stage: str) -> WorkflowStage:
        """After a HITL gate is approved, advance to the correct stage."""
        if review_stage == WorkflowStage.STRATEGY_REVIEW.value:
            return WorkflowStage.CONTENT_CREATION
        if review_stage == WorkflowStage.CONTENT_REVIEW.value:
            return WorkflowStage.SOP_CREATION
        raise ValueError(f"Unknown review stage: {review_stage}")

    @staticmethod
    def _stage_before_review(review_stage: str) -> WorkflowStage:
        """On rejection, go back to re-run the previous worker stage."""
        if review_stage == WorkflowStage.STRATEGY_REVIEW.value:
            return WorkflowStage.STRATEGY_PENDING
        if review_stage == WorkflowStage.CONTENT_REVIEW.value:
            return WorkflowStage.CONTENT_CREATION
        raise ValueError(f"Unknown review stage: {review_stage}")
