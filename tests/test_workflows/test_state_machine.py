"""Tests for the WorkflowState state machine."""

import pytest
from silo.models.workflow_state import WorkflowStage, WorkflowState, STAGE_TRANSITIONS


def make_state(stage: WorkflowStage) -> WorkflowState:
    """Create an in-memory WorkflowState at the given stage."""
    ws = WorkflowState()
    ws.id = "test-ws-id"
    ws.client_id = "test-client-id"
    ws.current_stage = stage.value
    ws.previous_stage = None
    ws.history = []
    ws.pending_approval = stage in (WorkflowStage.STRATEGY_REVIEW, WorkflowStage.CONTENT_REVIEW)
    return ws


class TestStageTransitions:
    def test_onboarding_to_strategy_pending(self):
        ws = make_state(WorkflowStage.ONBOARDING)
        assert ws.can_transition_to(WorkflowStage.STRATEGY_PENDING)

    def test_strategy_pending_to_strategy_review(self):
        ws = make_state(WorkflowStage.STRATEGY_PENDING)
        assert ws.can_transition_to(WorkflowStage.STRATEGY_REVIEW)

    def test_strategy_review_to_content_creation_on_approve(self):
        ws = make_state(WorkflowStage.STRATEGY_REVIEW)
        assert ws.can_transition_to(WorkflowStage.CONTENT_CREATION)

    def test_strategy_review_back_to_pending_on_reject(self):
        ws = make_state(WorkflowStage.STRATEGY_REVIEW)
        assert ws.can_transition_to(WorkflowStage.STRATEGY_PENDING)

    def test_content_creation_to_content_review(self):
        ws = make_state(WorkflowStage.CONTENT_CREATION)
        assert ws.can_transition_to(WorkflowStage.CONTENT_REVIEW)

    def test_content_review_to_sop_creation(self):
        ws = make_state(WorkflowStage.CONTENT_REVIEW)
        assert ws.can_transition_to(WorkflowStage.SOP_CREATION)

    def test_sop_creation_to_active(self):
        ws = make_state(WorkflowStage.SOP_CREATION)
        assert ws.can_transition_to(WorkflowStage.ACTIVE)

    def test_active_to_reporting(self):
        ws = make_state(WorkflowStage.ACTIVE)
        assert ws.can_transition_to(WorkflowStage.REPORTING)

    def test_reporting_back_to_active(self):
        ws = make_state(WorkflowStage.REPORTING)
        assert ws.can_transition_to(WorkflowStage.ACTIVE)

    def test_churned_has_no_transitions(self):
        ws = make_state(WorkflowStage.CHURNED)
        for stage in WorkflowStage:
            assert not ws.can_transition_to(stage)


class TestInvalidTransitions:
    def test_cannot_skip_from_onboarding_to_active(self):
        ws = make_state(WorkflowStage.ONBOARDING)
        assert not ws.can_transition_to(WorkflowStage.ACTIVE)

    def test_cannot_skip_from_onboarding_to_content(self):
        ws = make_state(WorkflowStage.ONBOARDING)
        assert not ws.can_transition_to(WorkflowStage.CONTENT_CREATION)

    def test_invalid_transition_raises(self):
        ws = make_state(WorkflowStage.ONBOARDING)
        with pytest.raises(ValueError, match="Invalid transition"):
            ws.transition(WorkflowStage.ACTIVE)


class TestTransitionEffect:
    def test_transition_updates_stage(self):
        ws = make_state(WorkflowStage.ONBOARDING)
        ws.transition(WorkflowStage.STRATEGY_PENDING)
        assert ws.current_stage == WorkflowStage.STRATEGY_PENDING.value
        assert ws.previous_stage == WorkflowStage.ONBOARDING.value

    def test_transition_appends_to_history(self):
        ws = make_state(WorkflowStage.ONBOARDING)
        ws.transition(WorkflowStage.STRATEGY_PENDING, notes="Onboarding complete")
        assert len(ws.history) == 1
        assert ws.history[0]["stage"] == WorkflowStage.ONBOARDING.value
        assert ws.history[0]["notes"] == "Onboarding complete"

    def test_review_stage_sets_pending_approval(self):
        ws = make_state(WorkflowStage.STRATEGY_PENDING)
        ws.transition(WorkflowStage.STRATEGY_REVIEW)
        assert ws.pending_approval is True

    def test_non_review_stage_clears_pending_approval(self):
        ws = make_state(WorkflowStage.STRATEGY_REVIEW)
        ws.pending_approval = True
        ws.transition(WorkflowStage.CONTENT_CREATION)
        assert ws.pending_approval is False


class TestHITLStages:
    def test_strategy_review_is_hitl(self):
        ws = make_state(WorkflowStage.STRATEGY_PENDING)
        ws.transition(WorkflowStage.STRATEGY_REVIEW)
        assert ws.pending_approval is True

    def test_content_review_is_hitl(self):
        ws = make_state(WorkflowStage.CONTENT_CREATION)
        ws.transition(WorkflowStage.CONTENT_REVIEW)
        assert ws.pending_approval is True
