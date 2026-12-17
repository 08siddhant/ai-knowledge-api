import os
from datetime import datetime, timezone

# Settings must exist before the app is imported.
os.environ.setdefault("API_SECRET_KEY", "test-secret")
os.environ.setdefault("GEMINI_API_KEY", "fake-gemini-key")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402

API_KEY = os.environ["API_SECRET_KEY"]


class FakeSession:
    """Minimal in-memory stand-in for AsyncSession."""

    def __init__(self, objects: dict | None = None):
        self.objects: dict[int, object] = objects or {}
        self.commits = 0
        self._next_id = max(self.objects, default=0) + 1

    def add(self, obj):
        obj.id = self._next_id
        obj.created_at = datetime.now(timezone.utc)
        self.objects[obj.id] = obj
        self._next_id += 1

    async def get(self, _model, obj_id):
        return self.objects.get(obj_id)

    async def delete(self, obj):
        self.objects.pop(obj.id, None)

    async def commit(self):
        self.commits += 1

    async def refresh(self, _obj):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


@pytest.fixture
def fake_session():
    return FakeSession()


@pytest.fixture
async def client(fake_session):
    async def override_get_db():
        yield fake_session

    app.dependency_overrides[get_db] = override_get_db
    # ASGITransport does not run the lifespan, so no real database connection is made.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
