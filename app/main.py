import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.config import get_settings
from app.database import Base, engine
from app.routes.bookmarks import router as bookmarks_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# OSError covers timeouts, refused connections and DNS failures.
DATABASE_ERRORS = (OSError, InterfaceError, OperationalError, PoolTimeoutError)


async def create_tables() -> None:
    """Create missing tables, retrying while a sleeping database wakes up."""
    attempts = get_settings().db_startup_attempts
    for attempt in range(1, attempts + 1):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            return
        except DATABASE_ERRORS as exc:
            if attempt == attempts:
                raise
            logger.warning("Database not ready (attempt %s/%s): %r", attempt, attempts, exc)
            await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on startup (use Alembic migrations for production schemas).
    await create_tables()
    yield
    await engine.dispose()


app = FastAPI(title="AI Knowledge API", version="1.0.0", lifespan=lifespan)
app.include_router(bookmarks_router)


async def database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Database error on %s %s: %r", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database is unavailable, please try again shortly"},
        headers={"Retry-After": "5"},
    )


for error_type in DATABASE_ERRORS:
    app.add_exception_handler(error_type, database_unavailable)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
