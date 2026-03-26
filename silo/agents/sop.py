"""SOPAgent — creates and manages Standard Operating Procedures."""

from silo.agents.base import BaseAgent


class SOPAgent(BaseAgent):
    prompt_name = "sop"
    tool_names = [
        "get_client_profile",
        "create_sop",
        "list_sops",
        "update_workflow_stage",
    ]
