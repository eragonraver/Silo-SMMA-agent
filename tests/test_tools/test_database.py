"""Tests for database CRUD tools."""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession


class TestClientTools:
    @pytest.mark.asyncio
    async def test_create_client_profile(self, db: AsyncSession):
        from silo.tools.database import create_client_profile
        result = await create_client_profile(
            db=db,
            business_name="Acme Fitness",
            industry="Health",
            niche="Personal training",
            target_audience="Adults 25–45",
            brand_voice="Motivating",
            usp="Results in 30 days",
            primary_contact_name="Alice",
            primary_contact_email="alice@acme.com",
            platforms=["instagram"],
        )
        assert result["status"] == "created"
        assert "client_id" in result
        assert result["business_name"] == "Acme Fitness"

    @pytest.mark.asyncio
    async def test_get_client_profile(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import get_client_profile
        client_id = sample_client["client_id"]
        client = await get_client_profile(client_id=client_id, db=db)
        assert client["business_name"] == "Test Fitness Co"
        assert "instagram" in client["platforms"]

    @pytest.mark.asyncio
    async def test_get_nonexistent_client(self, db: AsyncSession):
        from silo.tools.database import get_client_profile
        result = await get_client_profile(client_id="nonexistent-id", db=db)
        assert "error" in result

    @pytest.mark.asyncio
    async def test_list_clients(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import list_clients
        clients = await list_clients(db=db)
        assert len(clients) >= 1
        names = [c["business_name"] for c in clients]
        assert "Test Fitness Co" in names

    @pytest.mark.asyncio
    async def test_update_client_profile(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import update_client_profile, get_client_profile
        client_id = sample_client["client_id"]
        result = await update_client_profile(
            client_id=client_id,
            updates={"primary_goal": "Grow Instagram to 10K followers"},
            db=db,
        )
        assert result["status"] == "updated"
        client = await get_client_profile(client_id=client_id, db=db)
        assert client["primary_goal"] == "Grow Instagram to 10K followers"


class TestWorkflowTools:
    @pytest.mark.asyncio
    async def test_get_workflow_state(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import get_workflow_state
        client_id = sample_client["client_id"]
        ws = await get_workflow_state(client_id=client_id, db=db)
        assert ws["current_stage"] == "onboarding"
        assert ws["pending_approval"] is False

    @pytest.mark.asyncio
    async def test_advance_workflow(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import update_workflow_stage, get_workflow_state
        client_id = sample_client["client_id"]
        result = await update_workflow_stage(
            client_id=client_id,
            new_stage="strategy_pending",
            notes="Onboarding complete",
            db=db,
        )
        assert result["status"] == "transitioned"
        ws = await get_workflow_state(client_id=client_id, db=db)
        assert ws["current_stage"] == "strategy_pending"

    @pytest.mark.asyncio
    async def test_invalid_stage_transition(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import update_workflow_stage
        client_id = sample_client["client_id"]
        result = await update_workflow_stage(
            client_id=client_id,
            new_stage="active",  # Can't jump from onboarding to active
            db=db,
        )
        assert "error" in result


class TestCampaignTools:
    @pytest.mark.asyncio
    async def test_save_and_get_campaign(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import save_campaign, get_campaign
        client_id = sample_client["client_id"]

        save_result = await save_campaign(
            client_id=client_id,
            name="Test Fitness — 90-Day Strategy April 2026",
            objective="Grow Instagram to 5K followers in 90 days",
            target_platforms=["instagram"],
            content_pillars=[
                {"name": "Education", "post_frequency_per_week": 2, "example_topics": ["5-min workouts"]},
            ],
            db=db,
        )
        assert save_result["status"] == "saved"
        campaign_id = save_result["campaign_id"]

        campaign = await get_campaign(client_id=client_id, db=db)
        assert campaign["name"] == "Test Fitness — 90-Day Strategy April 2026"


class TestContentTools:
    @pytest.mark.asyncio
    async def test_create_and_list_content(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import create_content_item, list_content_items
        client_id = sample_client["client_id"]

        create_result = await create_content_item(
            client_id=client_id,
            platform="instagram",
            caption="Nobody talks about this but it's costing you gains.",
            content_type="reel",
            hook="Nobody talks about this.",
            hashtags=["#fitness", "#workout"],
            db=db,
        )
        assert create_result["status"] == "created"

        items = await list_content_items(client_id=client_id, db=db)
        assert len(items) == 1
        assert items[0]["platform"] == "instagram"

    @pytest.mark.asyncio
    async def test_bulk_create_content(self, db: AsyncSession, sample_client: dict):
        from silo.tools.database import bulk_create_content_items, list_content_items
        client_id = sample_client["client_id"]

        posts = [
            {"client_id": client_id, "platform": "instagram", "caption": f"Post {i}", "content_type": "reel"}
            for i in range(5)
        ]
        result = await bulk_create_content_items(items=posts, db=db)
        assert result["created_count"] == 5

        items = await list_content_items(client_id=client_id, db=db)
        assert len(items) == 5
