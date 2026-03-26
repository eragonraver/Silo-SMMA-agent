"""StrategyAgent — creates 90-day campaign strategy for a client."""

from silo.agents.base import BaseAgent
from silo.utils.config import settings


class StrategyAgent(BaseAgent):
    prompt_name = "strategy"
    tool_names = [
        "get_client_profile",
        "save_campaign",
        "get_campaign",
        "update_workflow_stage",
    ]

    @property
    def _model(self) -> str:
        # Use the more powerful model for deep strategic analysis
        return settings.strategy_model

    @_model.setter
    def _model(self, value: str) -> None:
        # Allow BaseAgent.__init__ to set this; we override via property
        pass
