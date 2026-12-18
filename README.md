# AI Knowledge API

[![Tests](https://github.com/08siddhant/ai-knowledge-api/actions/workflows/tests.yml/badge.svg)](https://github.com/08siddhant/ai-knowledge-api/actions/workflows/tests.yml)

A FastAPI service for saving bookmarks. When you save a URL it is stored immediately with
`status="processing"`; a background task then scrapes the page and asks Gemini
(`gemini-3.5-flash-lite` by default, set via `GEMINI_MODEL`) for a 2–3 sentence summary and 3–5 lowercase tags.

## Stack

- FastAPI + BackgroundTasks
- Async SQLAlchemy 2.0 + asyncpg + PostgreSQL (tags stored as JSONB with a GIN index)
- httpx + BeautifulSoup for scraping
- `google-genai` SDK for Gemini
- pytest + pytest-asyncio (AI and scraping are mocked, no database needed)

## Project layout

```
app/
  main.py            FastAPI app, lifespan (creates tables), /health
  config.py          Settings loaded from .env
  database.py        Async engine, session factory, get_db dependency
  models.py          Bookmark model (JSONB tags + GIN index, status enum)
  schemas.py         Pydantic request/response models
  auth.py            x-api-key header check
  routes/bookmarks.py
  services/
    scraper.py       Fetch page and extract readable text
    ai.py            Gemini summary + tags
    processing.py    Background task tying it together
tests/
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # then fill in the values
```

Create the database (tables are created automatically on startup):

```powershell
createdb ai_knowledge
```

## Run

```powershell
uvicorn app.main:app --reload
```

Interactive docs: http://localhost:8000/docs

## Endpoints

| Method | Path               | Auth        | Description                                         |
|--------|--------------------|-------------|-----------------------------------------------------|
| GET    | `/health`          | public      | Liveness check                                      |
| POST   | `/bookmarks`       | `x-api-key` | Save a URL (`{"url": "https://..."}`), returns 202  |
| GET    | `/bookmarks`       | public      | List; `?tag=python&limit=20&offset=0`               |
| DELETE | `/bookmarks/{id}`  | `x-api-key` | Delete a bookmark, returns 204                      |

Example:

```powershell
curl -X POST http://localhost:8000/bookmarks -H "x-api-key: <API_SECRET_KEY>" -H "Content-Type: application/json" -d '{\"url\": \"https://fastapi.tiangolo.com\"}'
curl "http://localhost:8000/bookmarks?tag=python"
```

A bookmark moves to `completed` once the summary and tags are saved, or to `failed` if
scraping or the Gemini call errors. Temporary Gemini errors (rate limits, 5xx, timeouts) are
retried first, up to 3 attempts in total.

If the database is asleep or unreachable, requests return `503` after a timeout (20 seconds
to connect, 10 seconds per query) instead of hanging.

## Tests

```powershell
pytest -v
```

The tests replace the database session and the Gemini/scraper calls with fakes, so they run
without PostgreSQL or an API key. GitHub Actions runs them on every push and pull request.

## License

[MIT](LICENSE)
