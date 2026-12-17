from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from app.config import get_settings

USER_AGENT = "Mozilla/5.0 (compatible; AIKnowledgeBot/1.0)"
NOISE_TAGS = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"]


@dataclass
class ScrapedPage:
    title: str | None
    text: str


async def scrape_page(url: str) -> ScrapedPage:
    """Fetch a page and return its title and readable text."""
    settings = get_settings()
    async with httpx.AsyncClient(
        timeout=settings.scrape_timeout_seconds,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        response = await client.get(url)
        response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else None

    for tag in soup(NOISE_TAGS):
        tag.decompose()

    text = " ".join(soup.get_text(separator=" ").split())
    return ScrapedPage(title=title, text=text[: settings.max_scraped_chars])
