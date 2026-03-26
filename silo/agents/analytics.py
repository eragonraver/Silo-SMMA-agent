"""AnalyticsAgent — pulls metrics and generates monthly performance reports."""

from silo.agents.base import BaseAgent


class AnalyticsAgent(BaseAgent):
    prompt_name = "analytics"
    tool_names = [
        "get_client_profile",
        "get_campaign",
        "list_content_items",
        "save_metrics_snapshot",
        "get_metrics_history",
        "update_workflow_stage",
    ]
