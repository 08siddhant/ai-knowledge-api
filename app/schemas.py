from datetime import datetime

from pydantic import BaseModel, ConfigDict, HttpUrl

from app.models import BookmarkStatus


class BookmarkCreate(BaseModel):
    url: HttpUrl


class BookmarkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    title: str | None
    summary: str | None
    tags: list[str]
    status: BookmarkStatus
    created_at: datetime | None


class BookmarkList(BaseModel):
    items: list[BookmarkRead]
    limit: int
    offset: int
