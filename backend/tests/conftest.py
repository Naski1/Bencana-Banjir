"""
Pytest configuration and fixtures
"""
import asyncio
import pytest
from typing import AsyncGenerator, Generator
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.main import app
from app.core.database import Base, get_db


# Test database URL (use SQLite for testing)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False
)

test_async_session_maker = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False
)


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for session scope"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(autouse=True)
async def setup_database():
    """Setup test database before each test"""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    """Override database dependency for testing"""
    async with test_async_session_maker() as session:
        yield session


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Get test database session"""
    async with test_async_session_maker() as session:
        yield session


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Get test client"""
    app.dependency_overrides[get_db] = override_get_db
    
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


@pytest.fixture
def sample_user_data():
    """Sample user registration data"""
    return {
        "phone": "081234567890",
        "password": "SecurePass123",
        "email": "test@example.com",
        "full_name": "Test User"
    }


@pytest.fixture
def sample_zone_data():
    """Sample disaster zone data"""
    return {
        "name": "Test Flood Zone",
        "description": "Test zone for unit testing",
        "disaster_type": "flood",
        "risk_level": 3,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[106.85, -6.22], [106.86, -6.22], [106.86, -6.21], [106.85, -6.21], [106.85, -6.22]]]
        }
    }


@pytest.fixture
def sample_alert_data():
    """Sample alert data"""
    return {
        "headline": "Test Alert - Banjir",
        "description": "This is a test alert for unit testing",
        "severity": "moderate",
        "event_type": "flood",
        "urgency": "immediate"
    }


@pytest.fixture
def sample_report_data():
    """Sample report data"""
    return {
        "type": "flood",
        "title": "Test Flood Report",
        "description": "Test description",
        "latitude": -6.2088,
        "longitude": 106.8456,
        "address": "Jl. Test No. 123"
    }
