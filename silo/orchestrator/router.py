"""AgentRouter — maps workflow stages to the correct specialist agent class."""

from __future__ import annotations

from typing import TYPE_CHECKING, Type

if TYPE_CHECKING:
    from silo.agents.base import BaseAgent

from silo.models.workflow_state import WorkflowStage


def get_agent_class(stage: str | WorkflowStage) -> Type["BaseAgent"]:
    """Return the agent class responsible for the given workflow stage."""
    # Lazy imports to avoid circular dependencies
    from silo.agents.onboarding import OnboardingAgent
    from silo.agents.strategy import StrategyAgent
    from silo.agents.content import ContentAgent
    from silo.agents.sop import SOPAgent
    from silo.agents.analytics import AnalyticsAgent

    stage_str = stage if isinstance(stage, str) else stage.value

    routing: dict[str, Type["BaseAgent"]] = {
        WorkflowStage.ONBOARDING.value:        OnboardingAgent,
        WorkflowStage.STRATEGY_PENDING.value:  StrategyAgent,
        WorkflowStage.CONTENT_CREATION.value:  ContentAgent,
        WorkflowStage.SOP_CREATION.value:      SOPAgent,
        WorkflowStage.REPORTING.value:         AnalyticsAgent,
    }

    agent_class = routing.get(stage_str)
    if agent_class is None:
        raise ValueError(
            f"No agent configured for stage '{stage_str}'. "
            f"Valid stages: {list(routing.keys())}"
        )
    return agent_class


# Stages that require human approval before advancing
HITL_STAGES = {
    WorkflowStage.STRATEGY_REVIEW.value,
    WorkflowStage.CONTENT_REVIEW.value,
}


def requires_approval(stage: str | WorkflowStage) -> bool:
    stage_str = stage if isinstance(stage, str) else stage.value
    return stage_str in HITL_STAGES
