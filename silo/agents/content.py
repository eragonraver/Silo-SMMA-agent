"""ContentAgent — generates a full month of social media content."""

from silo.agents.base import BaseAgent


class ContentAgent(BaseAgent):
    prompt_name = "content"
    tool_names = [
        "get_client_profile",
        "get_campaign",
        "list_content_items",
        "create_content_item",
        "bulk_create_content_items",
        "approve_content_batch",
        "update_workflow_stage",
    ]
