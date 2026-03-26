"""Shared pytest fixtures for Silo SMMA Agent tests."""

import asyncio
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from silo.db.engine import Base
import silo.models  # noqa: F401 — populate Base.metadata


# ── In-memory SQLite engine ───────────────────────────────────────────────────

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db() -> AsyncSession:
    """Provide a fresh in-memory SQLite session for each test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def sample_client(db: AsyncSession) -> dict:
    """Create a sample client and return its ID."""
    from silo.tools.database import create_client_profile
    result = await create_client_profile(
        db=db,
        business_name="Test Fitness Co",
        industry="Health & Fitness",
        niche="Online fitness coaching for busy professionals",
        target_audience="Working professionals aged 28–45 who want to get fit",
        brand_voice="Motivating, practical, no-fluff",
        usp="15-minute workouts that actually deliver results",
        primary_contact_name="Jane Smith",
        primary_contact_email="jane@testfitness.com",
        platforms=["instagram", "tiktok"],
        service_tier="growth",
        monthly_post_count=20,
    )
    return result
