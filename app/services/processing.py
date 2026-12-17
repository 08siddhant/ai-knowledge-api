import logging

from app import database
from app.models import Bookmark, BookmarkStatus
from app.services import ai, scraper

logger = logging.getLogger(__name__)


async def process_bookmark(bookmark_id: int) -> None:
    """Background task: scrape the page, ask Gemini for a summary/tags, update the row."""
    async with database.SessionLocal() as session:
        bookmark = await session.get(Bookmark, bookmark_id)
        if bookmark is None:
            logger.warning("Bookmark %s vanished before processing", bookmark_id)
            return

        try:
            page = await scraper.scrape_page(bookmark.url)
            if not page.text:
                raise ValueError("No readable text found on page")
            result = await ai.generate_summary_and_tags(page.title, page.text)

            bookmark.title = page.title
            bookmark.summary = result.summary
            bookmark.tags = result.tags
            bookmark.status = BookmarkStatus.completed
        except Exception:
            logger.exception("Failed to process bookmark %s", bookmark_id)
            bookmark.status = BookmarkStatus.failed

        await session.commit()
