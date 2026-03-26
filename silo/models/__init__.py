"""Import all models here so SQLAlchemy's metadata is populated."""

from silo.models.workflow_state import WorkflowState, WorkflowStage  # noqa: F401
from silo.models.client import ClientProfile  # noqa: F401
from silo.models.campaign import Campaign, ContentPillar  # noqa: F401
from silo.models.content import ContentItem, ContentType  # noqa: F401
from silo.models.sop import SOP, SOPStep  # noqa: F401
from silo.models.metrics import MetricsSnapshot  # noqa: F401
