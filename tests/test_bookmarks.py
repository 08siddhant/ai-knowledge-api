from unittest.mock import AsyncMock

from app.models import Bookmark, BookmarkStatus
from app.services import processing
from app.services.ai import AIResult
from app.services.scraper import ScrapedPage
from tests.conftest import API_KEY, FakeSession


async def test_health_is_public(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_create_bookmark_requires_api_key_and_queues_processing(
    client, fake_session, monkeypatch
):
    background = AsyncMock()
    monkeypatch.setattr("app.routes.bookmarks.process_bookmark", background)
    payload = {"url": "https://example.com/article"}

    no_key = await client.post("/bookmarks", json=payload)
    wrong_key = await client.post("/bookmarks", json=payload, headers={"x-api-key": "nope"})
    bad_url = await client.post(
        "/bookmarks", json={"url": "not-a-url"}, headers={"x-api-key": API_KEY}
    )
    ok = await client.post("/bookmarks", json=payload, headers={"x-api-key": API_KEY})

    assert no_key.status_code == 401
    assert wrong_key.status_code == 401
    assert bad_url.status_code == 422
    assert ok.status_code == 202
    body = ok.json()
    assert body["url"] == "https://example.com/article"
    assert body["status"] == "processing"
    assert body["tags"] == []
    assert fake_session.objects[body["id"]].status == BookmarkStatus.processing
    background.assert_awaited_once_with(body["id"])


async def test_process_bookmark_saves_ai_summary_and_tags(monkeypatch):
    bookmark = Bookmark(
        id=1, url="https://example.com", status=BookmarkStatus.processing, tags=[]
    )
    session = FakeSession({1: bookmark})
    monkeypatch.setattr(processing.database, "SessionLocal", lambda: session)

    scrape = AsyncMock(return_value=ScrapedPage(title="Example", text="Some page text"))
    ai_call = AsyncMock(
        return_value=AIResult(
            summary="A short summary. It has two sentences.",
            tags=["python", "fastapi", "web"],
        )
    )
    monkeypatch.setattr(processing.scraper, "scrape_page", scrape)
    monkeypatch.setattr(processing.ai, "generate_summary_and_tags", ai_call)

    await processing.process_bookmark(1)

    scrape.assert_awaited_once_with("https://example.com")
    ai_call.assert_awaited_once_with("Example", "Some page text")
    assert bookmark.status == BookmarkStatus.completed
    assert bookmark.title == "Example"
    assert bookmark.summary == "A short summary. It has two sentences."
    assert bookmark.tags == ["python", "fastapi", "web"]
    assert session.commits == 1
