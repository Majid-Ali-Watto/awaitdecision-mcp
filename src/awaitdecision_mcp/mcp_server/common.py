"""What every MCP tool shares: its annotations, a database session per call, and the app's address."""

from collections.abc import Callable

from fastapi import HTTPException
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from sqlalchemy.orm import Session, sessionmaker

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
ADDS_ONLY = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)


def run_in_session[T](sessions: sessionmaker[Session], fn: Callable[[Session], T]) -> T:
    """Runs ``fn`` with a session of its own. An HTTPException from a route function becomes a ToolError, whose
    text reaches the AI tool (for example the list of known projects)."""
    with sessions() as session:
        try:
            return fn(session)
        except HTTPException as exc:
            raise ToolError(exc.detail) from None


def base_url(ctx: Context | None) -> str:
    host = ((ctx.headers if ctx else None) or {}).get("host", "localhost:8077")
    return f"http://{host}"
