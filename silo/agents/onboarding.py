"""OnboardingAgent — converts client intake into a fully populated ClientProfile."""

from silo.agents.base import BaseAgent


class OnboardingAgent(BaseAgent):
    prompt_name = "onboarding"
    tool_names = [
        "create_client_profile",
        "update_client_profile",
        "get_client_profile",
        "get_workflow_state",
        "update_workflow_stage",
    ]
