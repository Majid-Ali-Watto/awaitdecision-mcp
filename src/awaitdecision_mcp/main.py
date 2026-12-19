from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker
from starlette.middleware.gzip import GZipMiddleware

from awaitdecision_mcp import __version__
from awaitdecision_mcp.api import router as api_router
from awaitdecision_mcp.auth import load_or_create_token
from awaitdecision_mcp.config import STATIC_DIR, Settings
from awaitdecision_mcp.database import create_schema, make_engine
from awaitdecision_mcp.mcp_server import build_mcp
from awaitdecision_mcp.security import SecurityMiddleware
from awaitdecision_mcp.services.backup import auto_backup, restrict_to_owner
from awaitdecision_mcp.services.questions import purge_old_trash


def create_app(settings: Settings | None = None, db_url: str | None = None) -> FastAPI:
    """The whole app. ``db_url`` overrides the settings' database, e.g. ``sqlite://`` for an in-memory one.
    The MCP token is read from (or created in) ``settings.mcp_token_path`` when the app is created."""
    settings = settings or Settings.from_env()
    engine = make_engine(db_url or settings.db_url)
    if engine.url.database and engine.url.database != ":memory:":
        # Before the schema changes or anything is purged, so the copy is the database as it was.
        auto_backup(Path(engine.url.database))
    create_schema(engine)
    if engine.url.database and engine.url.database != ":memory:":
        restrict_to_owner(Path(engine.url.database))
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions() as session:
        purge_old_trash(session)

    mcp_token = load_or_create_token(settings.mcp_token_path)
    mcp = build_mcp(sessions, allow_write=settings.mcp_write)
    # Stateful sessions with SSE responses: the server can ask the client a question during a call (elicitation, the
    # confirmation before a save). A stateless or JSON-only endpoint has no channel for that. A restart of the app
    # ends the sessions; the client reconnects and starts a new one.
    mcp_app = mcp.streamable_http_app(stateless_http=False, json_response=False)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield
        engine.dispose()

    app = FastAPI(
        title="AwaitDecision MCP",
        version=__version__,
        description="Questions that need a decision, grouped by project. UI at /, MCP at /mcp.",
        lifespan=lifespan,
    )
    app.state.sessions = sessions
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(SecurityMiddleware, allowed_hosts=settings.allowed_hosts, mcp_token=mcp_token)
    app.include_router(api_router, prefix="/api")

    app.router.routes.extend(mcp_app.routes)  # POST /mcp
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="ui")
    return app
