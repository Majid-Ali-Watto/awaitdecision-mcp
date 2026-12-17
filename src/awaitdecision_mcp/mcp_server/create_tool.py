"""``create_question``, the one MCP tool that writes. It only adds; see the package docstring for its safeguards."""

from datetime import date
from typing import Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from awaitdecision_mcp.api.questions import create_question as api_create_question
from awaitdecision_mcp.config import MCP_CREATE_MAX, MCP_CREATE_WINDOW_SECONDS
from awaitdecision_mcp.mcp_server.common import ADDS_ONLY, base_url, run_in_session
from awaitdecision_mcp.mcp_server.rate_limit import RateLimit
from awaitdecision_mcp.schemas import ExampleIn, LinkIn, QuestionCreate
from awaitdecision_mcp.services.similarity import similar_questions

# A title counts as similar when this share of its words is found in another question's title.
DUPLICATE_SCORE = 0.6


def validation_message(exc: ValidationError) -> str:
    return "Invalid question: " + "; ".join(
        f"{'.'.join(str(x) for x in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors(include_url=False)
    )


def register_create_question(server: MCPServer, sessions: sessionmaker[Session]) -> None:
    limit = RateLimit(MCP_CREATE_MAX, MCP_CREATE_WINDOW_SECONDS)

    @server.tool(annotations=ADDS_ONLY, structured_output=False)
    def create_question(
        title: str,
        projects: list[str],
        user_approved: bool,
        context: str = "",
        kind: Literal["question", "suggestion", "improvement"] = "question",
        topics: tuple[str, ...] = (),
        examples: tuple[ExampleIn, ...] = (),
        links: tuple[LinkIn, ...] = (),
        asked_to: str = "",
        priority: Literal["low", "normal", "high"] = "normal",
        due_date: date | None = None,
        blocked_by: tuple[int, ...] = (),
        duplicate_of: int | None = None,
        repo_path: str = "",
        branch: str = "",
        not_a_duplicate: bool = False,
        ctx: Context | None = None,
    ) -> str:
        """Save a new open question, only after the user approved the draft in chat (then user_approved=true).
        projects: existing names. context: Markdown, code refs as `path.py:42`. repo_path, branch: from git.
        not_a_duplicate: only if the user confirms it differs from the similar ones listed."""
        if not user_approved:
            raise ToolError(
                "Not saved. Show the user the full draft in the chat, and call again with user_approved=true only "
                "after they approve it."
            )
        try:
            body = QuestionCreate(
                title=title,
                context=context,
                projects=projects,
                topics=list(topics),
                examples=list(examples),
                kind=kind,
                priority=priority,
                asked_to=asked_to,
                source="claude",
                repo_path=repo_path,
                branch=branch,
                due_date=due_date,
                links=list(links),
                blocked_by=list(blocked_by),
                duplicate_of=duplicate_of,
            )
        except ValidationError as exc:
            raise ToolError(validation_message(exc)) from None

        def run(session: Session) -> str:
            if not not_a_duplicate:
                similar = [x for x in similar_questions(session, body.title) if x.score >= DUPLICATE_SCORE]
                if similar:
                    listed = "\n".join(f"#{x.id} {x.title} ({x.status})" for x in similar)
                    raise ToolError(
                        f"Not saved: these questions look alike:\n{listed}\nShow them to the user. If one is the "
                        "same question, add to it in the app instead. If the user confirms this one is different, "
                        "call again with not_a_duplicate=true."
                    )
            wait = limit.take()
            if wait:
                raise ToolError(
                    f"Not saved: at most {MCP_CREATE_MAX} questions per {MCP_CREATE_WINDOW_SECONDS // 60} minutes "
                    f"over MCP. Try again in {int(wait) + 1} seconds."
                )
            try:
                saved = api_create_question(body, session)
            except Exception:
                limit.give_back()
                raise
            link = f"{base_url(ctx)}/#id={saved.id}"
            return f"Saved #{saved.id} {saved.title} ({saved.kind}, open): {link}"

        return run_in_session(sessions, run)
