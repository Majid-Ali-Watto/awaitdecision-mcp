"""The MCP tools that read: search, decisions, similar titles, one question, projects."""

from typing import Literal

from mcp.server.mcpserver import Context, MCPServer
from sqlalchemy.orm import Session, sessionmaker

from awaitdecision_mcp.api.projects import list_projects as api_list_projects
from awaitdecision_mcp.api.questions import list_questions, read_question
from awaitdecision_mcp.mcp_server.common import READ_ONLY, base_url, run_in_session
from awaitdecision_mcp.mcp_server.formatting import (
    BLOCK_CHARS,
    DECISION_CHARS,
    DECISIONS_LIMIT,
    DECISIONS_MAX,
    SEARCH_LIMIT,
    SEARCH_MAX,
    SIMILAR_DECISION_CHARS,
    count_line,
    summary_line,
)
from awaitdecision_mcp.services.markdown import clip, question_markdown
from awaitdecision_mcp.services.questions import resolve_projects
from awaitdecision_mcp.services.similarity import similar_questions


def register_read_tools(server: MCPServer, sessions: sessionmaker[Session]) -> None:
    tool = server.tool(annotations=READ_ONLY, structured_output=False)

    def call(fn):
        return run_in_session(sessions, fn)

    @tool
    def search_questions(
        query: str = "",
        project: str = "",
        topic: str = "",
        status: Literal["open", "discussing", "done", ""] = "",
        kind: Literal["question", "suggestion", "improvement", ""] = "",
        priority: Literal["low", "normal", "high", ""] = "",
        asked_to: str = "",
        hybrid: bool = False,
        stale: bool = False,
        overdue: bool = False,
        decided: bool = False,
        sort: Literal["updated", "created", "priority", "due"] = "updated",
        limit: int = SEARCH_LIMIT,
    ) -> str:
        """Find questions, one line each. `query` is free text over everything; use `asked_to` for a person or team.
        Empty or false filters mean any."""

        def run(session: Session) -> str:
            project_id = resolve_projects(session, [project])[0].id if project else None
            result = list_questions(
                session,
                q=query or None,
                project=project_id,
                hybrid=hybrid,
                topic=topic or None,
                kind=kind or None,
                status_=status or None,
                priority=priority or None,
                asked_to=asked_to or None,
                stale=stale,
                overdue=overdue,
                decided=decided,
                sort=sort,
                limit=max(1, min(limit, SEARCH_MAX)),
            )
            lines = [count_line(len(result.items), result.total, "questions")]
            return "\n".join(lines + [summary_line(q) for q in result.items])

        return call(run)

    @tool
    def list_decisions(query: str = "", project: str = "", topic: str = "", limit: int = DECISIONS_LIMIT) -> str:
        """Agreed rules: decided questions with their decision. Check before coding a rule another team owns."""

        def run(session: Session) -> str:
            project_id = resolve_projects(session, [project])[0].id if project else None
            result = list_questions(
                session,
                q=query or None,
                project=project_id,
                topic=topic or None,
                decided=True,
                limit=max(1, min(limit, DECISIONS_MAX)),
            )
            lines = [count_line(len(result.items), result.total, "decisions")]
            for q in result.items:
                where = ", ".join(p.name for p in q.projects) + (f"; {', '.join(q.topics)}" if q.topics else "")
                status = "" if q.status == "done" else f", still {q.status}"
                lines.append(f"#{q.id} {q.title} ({where}; decided {(q.done_at or q.updated_at):%Y-%m-%d}{status})")
                lines.append("  " + clip(q.decision, DECISION_CHARS).replace("\n", "\n  "))
            return "\n".join(lines)

        return call(run)

    @tool
    def find_similar_questions(title: str) -> str:
        """Existing questions with a similar title. Call before drafting a new one."""

        def run(session: Session) -> str:
            found = similar_questions(session, title[:300])
            if not found:
                return "No similar questions."
            lines = []
            for x in found:
                lines.append(f"#{x.id} {x.title} ({x.status}, {round(x.score * 100)}% of the words match)")
                if x.decision:
                    lines.append("  Decision: " + clip(x.decision, SIMILAR_DECISION_CHARS).replace("\n", " "))
            return "\n".join(lines)

        return call(run)

    @tool
    def get_question(question_id: int, ctx: Context) -> str:
        """One question as Markdown, with its decision."""
        return call(lambda s: question_markdown(read_question(question_id, s), base_url(ctx), BLOCK_CHARS))

    @tool
    def list_projects() -> str:
        """Project names with open and total counts."""
        return call(
            lambda s: (
                "\n".join(f"{p.name}: {p.open_count} open, {p.total_count} in all" for p in api_list_projects(s))
                or "No projects yet."
            )
        )
