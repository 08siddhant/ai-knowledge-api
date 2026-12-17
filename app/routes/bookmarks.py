from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_api_key
from app.database import get_db
from app.models import Bookmark, BookmarkStatus
from app.schemas import BookmarkCreate, BookmarkList, BookmarkRead
from app.services.processing import process_bookmark

router = APIRouter(prefix="/bookmarks", tags=["bookmarks"])


@router.post(
    "",
    response_model=BookmarkRead,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
async def create_bookmark(
    payload: BookmarkCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> Bookmark:
    bookmark = Bookmark(url=str(payload.url), status=BookmarkStatus.processing, tags=[])
    db.add(bookmark)
    await db.commit()
    await db.refresh(bookmark)

    background_tasks.add_task(process_bookmark, bookmark.id)
    return bookmark


@router.get("", response_model=BookmarkList)
async def list_bookmarks(
    tag: str | None = Query(None, description="Only return bookmarks with this tag"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> BookmarkList:
    stmt = select(Bookmark).order_by(Bookmark.created_at.desc(), Bookmark.id.desc())
    if tag:
        # JSONB containment (@>) is served by the GIN index on tags.
        stmt = stmt.where(Bookmark.tags.contains([tag.strip().lower()]))
    stmt = stmt.limit(limit).offset(offset)

    rows = (await db.execute(stmt)).scalars().all()
    return BookmarkList(
        items=[BookmarkRead.model_validate(row) for row in rows], limit=limit, offset=offset
    )


@router.delete(
    "/{bookmark_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_api_key)],
)
async def delete_bookmark(bookmark_id: int, db: AsyncSession = Depends(get_db)) -> Response:
    bookmark = await db.get(Bookmark, bookmark_id)
    if bookmark is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bookmark not found")
    await db.delete(bookmark)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
