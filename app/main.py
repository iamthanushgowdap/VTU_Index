"""FastAPI application entrypoint for the VTU Academic Search Engine backend."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.db.base import Base
from app.db.seed import seed_all
from app.db.session import SessionLocal, engine


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    settings = get_settings()
    setup_logging(settings.LOG_LEVEL, settings.LOG_FORMAT)
    # Create tables automatically for local SQLite dev; use Alembic migrations on PostgreSQL
    if settings.is_sqlite:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_all(db)
        finally:
            db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=__version__,
        description=(
            "Phase 1 backend API for the AI-powered VTU Academic Search Engine. "
            "Unified multi-source discovery, academic classification, deduplication, "
            "hybrid search ranking, and optional LLM query understanding."
        ),
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url=f"{settings.API_V1_PREFIX}/docs",
        redoc_url=f"{settings.API_V1_PREFIX}/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    static_dir = Path(__file__).parent / "static"
    index_path = static_dir / "index.html"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    def test_console() -> FileResponse:
        return FileResponse(index_path)

    return app


app = create_app()
