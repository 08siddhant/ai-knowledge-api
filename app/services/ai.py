from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import get_settings


class AIResult(BaseModel):
    summary: str = Field(description="A 2-3 sentence summary of the page")
    tags: list[str] = Field(description="3-5 short lowercase topic tags")


PROMPT = """You are a bookmarking assistant. Read the web page content below and respond with JSON:
- "summary": a concise 2-3 sentence summary of what the page is about.
- "tags": 3 to 5 short, lowercase topic tags (single words or short hyphenated phrases).

Page title: {title}

Page content:
{text}
"""


def _normalize_tags(tags: list[str]) -> list[str]:
    seen: list[str] = []
    for tag in tags:
        clean = tag.strip().lower()
        if clean and clean not in seen:
            seen.append(clean)
    return seen[:5]


async def generate_summary_and_tags(title: str | None, text: str) -> AIResult:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=int(settings.gemini_timeout_seconds * 1000),  # milliseconds, per attempt
            # Retries only temporary errors (rate limits, 5xx, timeouts), not bad keys or models.
            retry_options=types.HttpRetryOptions(
                attempts=settings.gemini_max_attempts, initial_delay=1.0, max_delay=10.0
            ),
        ),
    )
    response = await client.aio.models.generate_content(
        model=settings.gemini_model,
        contents=PROMPT.format(title=title or "(none)", text=text),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AIResult,
            temperature=0.3,
        ),
    )
    result = AIResult.model_validate_json(response.text)
    result.tags = _normalize_tags(result.tags)
    return result
