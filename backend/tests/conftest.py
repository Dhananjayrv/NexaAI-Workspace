"""
Pytest configuration and fixtures for NexaAI Workspace backend tests.

Provides fixtures for:
- Test database (async SQLAlchemy with PostgreSQL)
- Async HTTP client for API testing
- Authentication helpers
- Mock AI providers
- Testcontainers for real PostgreSQL, Redis, MinIO
"""
import asyncio
import os
from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.core.config import settings
from app.core.db_async import get_session
from app.main import app
from app.models import (
    User,
    Workspace,
    WorkspaceMember,
    Project,
    Conversation,
    Message,
    AIProvider,
    File,
    Document,
    DocumentChunk,
    UsageRecord,
    APIKey,
    Plan,
    Subscription,
    BillingEvent,
    AuditLog,
)
from app.models.user import UserCreate
from app.services.auth_service import AuthService
from app.services.provider_service import ProviderService
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers

# Test database URL - uses testcontainers in integration tests
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/nexaai_test"
)

# Test Redis URL
TEST_REDIS_URL = os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1")

# Test MinIO settings
TEST_MINIO_ENDPOINT = os.getenv("TEST_MINIO_ENDPOINT", "localhost:9000")
TEST_MINIO_ACCESS_KEY = os.getenv("TEST_MINIO_ACCESS_KEY", "minioadmin")
TEST_MINIO_SECRET_KEY = os.getenv("TEST_MINIO_SECRET_KEY", "minioadmin")
TEST_MINIO_BUCKET = os.getenv("TEST_MINIO_BUCKET", "nexaai-test")


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        pool_pre_ping=True,
    )
    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="function")
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a new database session for each test."""
    async_session = async_sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        yield session
        # Rollback any changes after test
        await session.rollback()


@pytest.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create an async test client with overridden database dependency."""
    
    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
        yield db_session
    
    app.dependency_overrides[get_session] = override_get_session
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def sync_client() -> Generator[Any, None, None]:
    """Create a synchronous test client for simpler tests."""
    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c


# Authentication fixtures
@pytest.fixture(scope="function")
async def superuser_token_headers(client: AsyncClient) -> dict[str, str]:
    """Get authentication headers for superuser."""
    return await get_superuser_token_headers(client)


@pytest.fixture(scope="function")
async def normal_user_token_headers(
    client: AsyncClient, db_session: AsyncSession
) -> dict[str, str]:
    """Get authentication headers for normal user."""
    return await authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db_session
    )


@pytest.fixture(scope="function")
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user."""
    from app.core.security import get_password_hash
    
    user = User(
        email="test@example.com",
        hashed_password=get_password_hash("testpassword123"),
        full_name="Test User",
        is_active=True,
        is_superuser=False,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
async def test_superuser(db_session: AsyncSession) -> User:
    """Create a test superuser."""
    from app.core.security import get_password_hash
    
    user = User(
        email="admin@example.com",
        hashed_password=get_password_hash("adminpassword123"),
        full_name="Admin User",
        is_active=True,
        is_superuser=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
async def user_token_headers(
    client: AsyncClient, test_user: User
) -> dict[str, str]:
    """Get authentication headers for a specific test user."""
    login_data = {
        "username": test_user.email,
        "password": "testpassword123",
    }
    response = await client.post("/api/v1/auth/login", data=login_data)
    tokens = response.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture(scope="function")
async def superuser_token_headers_async(
    client: AsyncClient, test_superuser: User
) -> dict[str, str]:
    """Get authentication headers for test superuser."""
    login_data = {
        "username": test_superuser.email,
        "password": "adminpassword123",
    }
    response = await client.post("/api/v1/auth/login", data=login_data)
    tokens = response.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


# Workspace fixtures
@pytest.fixture(scope="function")
async def test_workspace(db_session: AsyncSession, test_user: User) -> Workspace:
    """Create a test workspace."""
    workspace = Workspace(
        name="Test Workspace",
        description="A test workspace",
        owner_id=test_user.id,
    )
    db_session.add(workspace)
    await db_session.commit()
    await db_session.refresh(workspace)
    
    # Add owner as member
    member = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=test_user.id,
        role="owner",
    )
    db_session.add(member)
    await db_session.commit()
    return workspace


@pytest.fixture(scope="function")
async def test_workspace_with_members(
    db_session: AsyncSession, test_user: User
) -> tuple[Workspace, list[User]]:
    """Create a test workspace with multiple members."""
    from app.core.security import get_password_hash
    
    workspace = Workspace(
        name="Team Workspace",
        description="A workspace with members",
        owner_id=test_user.id,
    )
    db_session.add(workspace)
    await db_session.commit()
    await db_session.refresh(workspace)
    
    # Add owner
    owner_member = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=test_user.id,
        role="owner",
    )
    db_session.add(owner_member)
    
    # Create additional users
    users = []
    roles = ["admin", "member", "viewer"]
    for i, role in enumerate(roles):
        user = User(
            email=f"member{i}@example.com",
            hashed_password=get_password_hash("password123"),
            full_name=f"Member {i}",
            is_active=True,
        )
        db_session.add(user)
        await db_session.flush()
        users.append(user)
        
        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user.id,
            role=role,
        )
        db_session.add(member)
    
    await db_session.commit()
    return workspace, [test_user] + users


@pytest.fixture(scope="function")
async def test_project(
    db_session: AsyncSession, test_workspace: Workspace, test_user: User
) -> Project:
    """Create a test project."""
    project = Project(
        name="Test Project",
        description="A test project",
        workspace_id=test_workspace.id,
        created_by_id=test_user.id,
    )
    db_session.add(project)
    await db_session.commit()
    await db_session.refresh(project)
    return project


# AI Provider fixtures
@pytest.fixture(scope="function")
async def mock_ai_provider() -> MagicMock:
    """Create a mock AI provider for unit testing."""
    provider = MagicMock(spec=ProviderService)
    provider.chat_completion = AsyncMock()
    provider.stream_chat_completion = AsyncMock()
    provider.get_embeddings = AsyncMock()
    provider.list_models = AsyncMock(return_value=[])
    provider.health_check = AsyncMock(return_value=True)
    return provider


@pytest.fixture(scope="function")
async def test_ai_provider(db_session: AsyncSession) -> AIProvider:
    """Create a test AI provider configuration."""
    provider = AIProvider(
        name="Test OpenAI",
        provider_type="openai",
        api_key_encrypted="encrypted_test_key",
        base_url="https://api.openai.com/v1",
        is_active=True,
        is_default=True,
        config={"models": ["gpt-4", "gpt-3.5-turbo"]},
    )
    db_session.add(provider)
    await db_session.commit()
    await db_session.refresh(provider)
    return provider


# Conversation/Message fixtures
@pytest.fixture(scope="function")
async def test_conversation(
    db_session: AsyncSession, test_project: Project, test_user: User
) -> Conversation:
    """Create a test conversation."""
    conversation = Conversation(
        title="Test Conversation",
        project_id=test_project.id,
        user_id=test_user.id,
        model="gpt-4",
        system_prompt="You are a helpful assistant.",
    )
    db_session.add(conversation)
    await db_session.commit()
    await db_session.refresh(conversation)
    return conversation


@pytest.fixture(scope="function")
async def test_messages(
    db_session: AsyncSession, test_conversation: Conversation, test_user: User
) -> list[Message]:
    """Create test messages in a conversation."""
    messages = []
    for i in range(3):
        msg = Message(
            conversation_id=test_conversation.id,
            role="user" if i % 2 == 0 else "assistant",
            content=f"Test message {i}",
            user_id=test_user.id if i % 2 == 0 else None,
            model="gpt-4" if i % 2 == 1 else None,
            tokens_used=100 if i % 2 == 1 else None,
        )
        db_session.add(msg)
        messages.append(msg)
    
    await db_session.commit()
    for msg in messages:
        await db_session.refresh(msg)
    return messages


# File/Document fixtures
@pytest.fixture(scope="function")
async def test_file(
    db_session: AsyncSession, test_workspace: Workspace, test_user: User
) -> File:
    """Create a test file record."""
    file = File(
        filename="test.pdf",
        original_filename="test.pdf",
        content_type="application/pdf",
        size=1024,
        storage_path="test/test.pdf",
        workspace_id=test_workspace.id,
        uploaded_by_id=test_user.id,
    )
    db_session.add(file)
    await db_session.commit()
    await db_session.refresh(file)
    return file


@pytest.fixture(scope="function")
async def test_document(
    db_session: AsyncSession, test_file: File, test_workspace: Workspace
) -> Document:
    """Create a test document."""
    document = Document(
        file_id=test_file.id,
        workspace_id=test_workspace.id,
        title="Test Document",
        content="This is test document content for RAG.",
        doc_metadata={"source": "test"},
        status="completed",
    )
    db_session.add(document)
    await db_session.commit()
    await db_session.refresh(document)
    return document


@pytest.fixture(scope="function")
async def test_document_chunks(
    db_session: AsyncSession, test_document: Document
) -> list[DocumentChunk]:
    """Create test document chunks with embeddings."""
    import numpy as np
    
    chunks = []
    for i in range(5):
        # Create a simple embedding vector (384 dimensions for all-MiniLM-L6-v2)
        embedding = np.random.rand(384).astype(np.float32).tolist()
        
        chunk = DocumentChunk(
            document_id=test_document.id,
            content=f"Chunk {i} of the test document with relevant content.",
            chunk_index=i,
            embedding=embedding,
            metadata={"page": i + 1},
        )
        db_session.add(chunk)
        chunks.append(chunk)
    
    await db_session.commit()
    for chunk in chunks:
        await db_session.refresh(chunk)
    return chunks


# Billing fixtures
@pytest.fixture(scope="function")
async def test_plan(db_session: AsyncSession) -> Plan:
    """Create a test billing plan."""
    plan = Plan(
        name="Pro",
        description="Professional plan",
        price_monthly=29.0,
        price_yearly=290.0,
        max_workspaces=10,
        max_members_per_workspace=50,
        max_projects_per_workspace=100,
        max_api_calls_per_month=100000,
        max_storage_gb=10,
        features={"rag": True, "analytics": True, "api_access": True},
        is_active=True,
    )
    db_session.add(plan)
    await db_session.commit()
    await db_session.refresh(plan)
    return plan


@pytest.fixture(scope="function")
async def test_subscription(
    db_session: AsyncSession, test_workspace: Workspace, test_plan: Plan
) -> Subscription:
    """Create a test subscription."""
    from datetime import datetime, timedelta
    
    subscription = Subscription(
        workspace_id=test_workspace.id,
        plan_id=test_plan.id,
        status="active",
        current_period_start=datetime.utcnow(),
        current_period_end=datetime.utcnow() + timedelta(days=30),
        cancel_at_period_end=False,
    )
    db_session.add(subscription)
    await db_session.commit()
    await db_session.refresh(subscription)
    return subscription


# Usage fixtures
@pytest.fixture(scope="function")
async def test_api_key(
    db_session: AsyncSession, test_workspace: Workspace, test_user: User
) -> APIKey:
    """Create a test API key."""
    from app.core.security import get_password_hash
    import secrets
    
    key = secrets.token_urlsafe(32)
    api_key = APIKey(
        name="Test API Key",
        key_hash=get_password_hash(key),
        key_prefix=key[:8],
        workspace_id=test_workspace.id,
        created_by_id=test_user.id,
        is_active=True,
    )
    db_session.add(api_key)
    await db_session.commit()
    await db_session.refresh(api_key)
    # Store the raw key for testing
    api_key._raw_key = key
    return api_key


@pytest.fixture(scope="function")
async def test_usage_records(
    db_session: AsyncSession, test_workspace: Workspace, test_user: User
) -> list[UsageRecord]:
    """Create test usage records."""
    from datetime import datetime, timedelta
    
    records = []
    for i in range(10):
        record = UsageRecord(
            workspace_id=test_workspace.id,
            user_id=test_user.id,
            endpoint="/api/v1/chat/completions",
            model="gpt-4",
            prompt_tokens=100 + i * 10,
            completion_tokens=50 + i * 5,
            total_tokens=150 + i * 15,
            cost_usd=0.001 * (i + 1),
            request_duration_ms=500 + i * 50,
            status_code=200,
            created_at=datetime.utcnow() - timedelta(days=i),
        )
        db_session.add(record)
        records.append(record)
    
    await db_session.commit()
    for record in records:
        await db_session.refresh(record)
    return records


# Mock AI provider responses
@pytest.fixture
def mock_openai_response() -> dict[str, Any]:
    """Mock OpenAI chat completion response."""
    return {
        "id": "chatcmpl-test123",
        "object": "chat.completion",
        "created": 1699999999,
        "model": "gpt-4",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "This is a test response from the AI.",
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 50,
            "completion_tokens": 20,
            "total_tokens": 70,
        },
    }


@pytest.fixture
def mock_openai_streaming_chunks() -> list[dict[str, Any]]:
    """Mock OpenAI streaming response chunks."""
    return [
        {
            "id": "chatcmpl-test123",
            "object": "chat.completion.chunk",
            "created": 1699999999,
            "model": "gpt-4",
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": "This "},
                    "finish_reason": None,
                }
            ],
        },
        {
            "id": "chatcmpl-test123",
            "object": "chat.completion.chunk",
            "created": 1699999999,
            "model": "gpt-4",
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": "is "},
                    "finish_reason": None,
                }
            ],
        },
        {
            "id": "chatcmpl-test123",
            "object": "chat.completion.chunk",
            "created": 1699999999,
            "model": "gpt-4",
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": "a test "},
                    "finish_reason": None,
                }
            ],
        },
        {
            "id": "chatcmpl-test123",
            "object": "chat.completion.chunk",
            "created": 1699999999,
            "model": "gpt-4",
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": "response."},
                    "finish_reason": "stop",
                }
            ],
        },
    ]


@pytest.fixture
def mock_embedding_response() -> dict[str, Any]:
    """Mock embedding response."""
    import numpy as np
    return {
        "object": "list",
        "data": [
            {
                "object": "embedding",
                "embedding": np.random.rand(1536).astype(np.float32).tolist(),
                "index": 0,
            }
        ],
        "model": "text-embedding-3-small",
        "usage": {"prompt_tokens": 10, "total_tokens": 10},
    }


# Test utilities
@pytest.fixture
def sample_chat_request() -> dict[str, Any]:
    """Sample chat completion request."""
    return {
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Hello, how are you?"},
        ],
        "model": "gpt-4",
        "temperature": 0.7,
        "max_tokens": 1000,
        "stream": False,
    }


@pytest.fixture
def sample_rag_query() -> dict[str, Any]:
    """Sample RAG query request."""
    return {
        "query": "What is the main topic of the document?",
        "project_id": "test-project-id",
        "top_k": 5,
        "similarity_threshold": 0.7,
        "rerank": True,
    }


# Cleanup fixtures
@pytest.fixture(autouse=True, scope="function")
async def cleanup_db(db_session: AsyncSession):
    """Automatically clean up database after each test."""
    yield
    # Delete in reverse order of dependencies
    tables = [
        DocumentChunk, Document, File, Message, Conversation, Project,
        WorkspaceMember, Workspace, UsageRecord, APIKey, BillingEvent,
        Subscription, Plan, AuditLog, AIProvider, User,
    ]
    for table in tables:
        await db_session.execute(delete(table))
    await db_session.commit()


# Pytest markers
def pytest_configure(config):
    """Configure pytest markers."""
    config.addinivalue_line("markers", "unit: Unit tests")
    config.addinivalue_line("markers", "integration: Integration tests")
    config.addinivalue_line("markers", "api: API contract tests")
    config.addinivalue_line("markers", "ai: AI/ML specific tests")
    config.addinivalue_line("markers", "slow: Slow running tests")
    config.addinivalue_line("markers", "requires_db: Tests requiring database")
    config.addinivalue_line("markers", "requires_redis: Tests requiring Redis")
    config.addinivalue_line("markers", "requires_minio: Tests requiring MinIO")


# Hypothesis settings
from hypothesis import settings as hypothesis_settings
hypothesis_settings.register_profile(
    "ci",
    max_examples=100,
    deadline=None,
    suppress_health_check=[hypothesis_settings.HealthCheck.too_slow],
)
hypothesis_settings.load_profile("ci")