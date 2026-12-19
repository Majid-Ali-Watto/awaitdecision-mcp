"""MCP resources: context the client application attaches itself (in Claude Code, `@` and the server's resource),
unlike tools, which the AI calls. They give the same text as the read tools.

- ``awaitdecision://decisions``: every agreed rule.
- ``awaitdecision://projects/{project}/decisions``: the agreed rules of one project.
- ``awaitdecision://questions/{question_id}``: one question as Markdown."""

from collections.abc import Callable

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from sqlalchemy.orm import Session, sessionmaker

from awaitdecision_mcp.mcp_server.common import base_url, run_in_session
from awaitdecision_mcp.mcp_server.formatting import DECISIONS_MAX
from awaitdecision_mcp.mcp_server.read_tools import decisions_text, question_text

MARKDOWN = "text/markdown"
DECISIONS_URI = "awaitdecision://decisions"


def read[T](sessions: sessionmaker[Session], fn: Callable[[Session], T]) -> T:
    """``run_in_session`` for a resource: an unknown project or question is a resource error, with the app's text."""
    try:
        return run_in_session(sessions, fn)
    except ToolError as exc:
        raise ResourceError(str(exc)) from None


def register_resources(server: MCPServer, sessions: sessionmaker[Session]) -> None:
    @server.resource(
        DECISIONS_URI,
        name="decisions",
        title="Agreed rules",
        description="Every decided question with its decision: the rules teams agreed on. Stored data.",
        mime_type=MARKDOWN,
    )
    def all_decisions() -> str:
        return read(sessions, lambda s: decisions_text(s, limit=DECISIONS_MAX))

    @server.resource(
        "awaitdecision://projects/{project}/decisions",
        name="project-decisions",
        title="Agreed rules of a project",
        description="The decided questions of one project (an existing project name) with their decision.",
        mime_type=MARKDOWN,
    )
    def project_decisions(project: str) -> str:
        return read(sessions, lambda s: decisions_text(s, project=project, limit=DECISIONS_MAX))

    @server.resource(
        "awaitdecision://questions/{question_id}",
        name="question",
        title="Question",
        description="One question as Markdown, with its decision, like get_question.",
        mime_type=MARKDOWN,
    )
    def question(question_id: int, ctx: Context) -> str:
        return read(sessions, lambda s: question_text(s, question_id, base_url(ctx)))
