from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker
from starlette.middleware.gzip import GZipMiddleware

from open_questions import __version__
from open_questions.api import router as api_router
from open_questions.config import PACKAGE_DIR, STATIC_DIR, Settings
from open_questions.database import create_schema, make_engine
from open_questions.mcp_server import build_mcp
from open_questions.security import SecurityMiddleware
from open_questions.services.backup import auto_backup
from open_questions.services.questions import purge_old_trash

LLMS_TXT = (PACKAGE_DIR / "llms.txt").read_text()


def create_app(settings: Settings | None = None, db_url: str | None = None) -> FastAPI:
    """The whole app. ``db_url`` overrides the settings' database, e.g. ``sqlite://`` for an in-memory one."""
    settings = settings or Settings.from_env()
    engine = make_engine(db_url or settings.db_url)
    if engine.url.database and engine.url.database != ":memory:":
        # Before the schema changes or anything is purged, so the copy is the database as it was.
        auto_backup(Path(engine.url.database))
    create_schema(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions() as session:
        purge_old_trash(session)

    mcp = build_mcp(sessions)
    # Stateless JSON: each MCP call stands alone, so a restart of the app never leaves a client with a dead session.
    mcp_app = mcp.streamable_http_app(stateless_http=True, json_response=True)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield
        engine.dispose()

    app = FastAPI(
        title="Open Questions",
        version=__version__,
        description="Questions that need a decision, grouped by project. UI at /, MCP at /mcp, guide at /llms.txt.",
        lifespan=lifespan,
    )
    app.state.sessions = sessions
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(SecurityMiddleware, allowed_hosts=settings.allowed_hosts)
    app.include_router(api_router, prefix="/api")

    @app.get("/llms.txt", include_in_schema=False)
    def llms_txt(request: Request) -> PlainTextResponse:
        return PlainTextResponse(LLMS_TXT.replace("{base}", str(request.base_url).rstrip("/")))

    app.router.routes.extend(mcp_app.routes)  # POST /mcp
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="ui")
    return app
