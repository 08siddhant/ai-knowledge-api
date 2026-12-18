import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import AsyncMock

import pytest
from google.genai.errors import APIError

from app.models import Bookmark, BookmarkStatus
from app.services import ai, processing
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


async def test_database_timeout_returns_503(client, fake_session, monkeypatch):
    monkeypatch.setattr(fake_session, "get", AsyncMock(side_effect=TimeoutError()))

    response = await client.delete("/bookmarks/1", headers={"x-api-key": API_KEY})

    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"]


@pytest.mark.parametrize(
    ("first_status", "expected_calls"),
    [(503, 2), (404, 1)],
    ids=["temporary-error-is-retried", "permanent-error-is-not"],
)
async def test_gemini_retry(monkeypatch, first_status, expected_calls):
    """Run the real SDK against a local server that fails once, then succeeds."""
    answer = json.dumps({"summary": "Fine.", "tags": ["Python", "python", "api"]})
    calls = []

    class FakeGemini(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            calls.append(self.path)
            if len(calls) == 1:
                status, body = first_status, {"error": {"code": first_status, "message": "no"}}
            else:
                content = {"role": "model", "parts": [{"text": answer}]}
                status, body = 200, {"candidates": [{"content": content}]}
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGemini)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    try:
        if expected_calls == 2:
            result = await ai.generate_summary_and_tags("Title", "Text")
            assert result.tags == ["python", "api"]
        else:
            with pytest.raises(APIError):
                await ai.generate_summary_and_tags("Title", "Text")
    finally:
        server.shutdown()
        server.server_close()

    assert len(calls) == expected_calls
