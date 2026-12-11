"""Read-only MCP server, so any MCP-capable AI tool (Claude Code, Cursor, Codex, Gemini CLI, Copilot) can look up
questions. It is served by the same app at ``/mcp`` (streamable HTTP). Saving a question stays on the REST API, where
the rule "only after the user approves" applies.
"""

from typing import Any, Literal

from fastapi import HTTPException
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from sqlalchemy.orm import Session, sessionmaker

from open_questions.api.projects import list_projects as api_list_projects
from open_questions.api.questions import list_questions, read_question
from open_questions.services.markdown import question_markdown
from open_questions.services.questions import resolve_projects
from open_questions.services.similarity import similar_questions

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

INSTRUCTIONS = (
    "Open Questions holds questions that need a decision from another person or team before code can change, "
    "and suggestions and improvements raised along the way, "
    "grouped by project (for example a rule that two services handle differently). Search it before proposing a "
    "rule that another team may own, and cite the question number. These tools only read. To add or answer a "
    "question, draft it for the user first and use the REST API only after they approve (see /llms.txt)."
)


def _base_url(ctx: Context) -> str:
    host = (ctx.headers or {}).get("host", "localhost:8077")
    return f"http://{host}"


def build_mcp(sessions: sessionmaker[Session]) -> MCPServer:
    server = MCPServer("open-questions", instructions=INSTRUCTIONS)

    def _call(fn):
        with sessions() as session:
            try:
                return fn(session)
            except HTTPException as exc:
                # A ToolError's text reaches the AI tool (for example the list of known projects).
                raise ToolError(exc.detail) from None

    @server.tool(annotations=READ_ONLY)
    def search_questions(
        query: str = "",
        project: str = "",
        topic: str = "",
        status: Literal["open", "discussing", "done", ""] = "",
        kind: Literal["question", "suggestion", "improvement", ""] = "",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Find questions. Every word of `query` must match the title, context, decision, examples, notes, links,
        topics, projects, branch or who it was asked to. `project` and `topic` are names; `status` and `kind` ""
        mean any.
        Returns summaries, newest change first; call get_question for the full text."""

        def run(session: Session) -> list[dict[str, Any]]:
            project_id = resolve_projects(session, [project])[0].id if project else None
            result = list_questions(
                session,
                q=query or None,
                project=project_id,
                topic=topic or None,
                status_=status or None,
                kind=kind or None,
                limit=max(1, min(limit, 100)),
            )
            return [
                {
                    "id": q.id,
                    "kind": q.kind,
                    "title": q.title,
                    "status": q.status,
                    "priority": q.priority,
                    "projects": [p.name for p in q.projects],
                    "topics": q.topics,
                    "asked_to": q.asked_to,
                    "branch": q.branch,
                    "due_date": q.due_date.isoformat() if q.due_date else None,
                    "blocked_by": [b.id for b in q.blocked_by],
                    "duplicate_of": q.duplicate_of.id if q.duplicate_of else None,
                    "has_decision": bool(q.decision),
                    "updated_at": q.updated_at.isoformat(),
                }
                for q in result.items
            ]

        return _call(run)

    @server.tool(annotations=READ_ONLY)
    def list_decisions(query: str = "", project: str = "", topic: str = "", limit: int = 50) -> list[dict[str, Any]]:
        """Rules that are already decided: every question with a recorded decision, with the decision text.
        Check this before writing code for a rule another team owns, and follow what it says. `query`, `project`
        and `topic` narrow it as in search_questions."""

        def run(session: Session) -> list[dict[str, Any]]:
            project_id = resolve_projects(session, [project])[0].id if project else None
            result = list_questions(
                session,
                q=query or None,
                project=project_id,
                topic=topic or None,
                decided=True,
                limit=max(1, min(limit, 200)),
            )
            return [
                {
                    "id": q.id,
                    "kind": q.kind,
                    "title": q.title,
                    "decision": q.decision,
                    "status": q.status,
                    "projects": [p.name for p in q.projects],
                    "topics": q.topics,
                    "decided_at": (q.done_at or q.updated_at).isoformat(),
                }
                for q in result.items
            ]

        return _call(run)

    @server.tool(annotations=READ_ONLY)
    def find_similar_questions(title: str) -> list[dict[str, Any]]:
        """Questions whose titles share words with `title`, most alike first, with any decision already made.
        Call it before drafting a new question, so a duplicate is not saved."""
        return _call(lambda s: [x.model_dump() for x in similar_questions(s, title[:300])])

    @server.tool(annotations=READ_ONLY)
    def get_question(question_id: int, ctx: Context) -> str:
        """The full question as Markdown: context, examples, the decision if one was recorded, and the repository
        and branch it was asked from."""
        return _call(lambda s: question_markdown(read_question(question_id, s), _base_url(ctx)))

    @server.tool(annotations=READ_ONLY)
    def list_projects() -> list[dict[str, Any]]:
        """Projects with their number of questions still open and in total."""
        return _call(lambda s: [p.model_dump(exclude={"color"}) for p in api_list_projects(s)])

    return server
