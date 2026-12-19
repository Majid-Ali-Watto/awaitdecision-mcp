"""``create_question``, the one MCP tool that writes. It only adds; see the package docstring for its safeguards."""

import asyncio
from collections.abc import Callable
from datetime import date
from typing import Literal

from mcp.server.elicitation import AcceptedElicitation
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.shared.exceptions import MCPError
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session, sessionmaker

from awaitdecision_mcp.api.questions import create_question as api_create_question
from awaitdecision_mcp.config import MCP_CREATE_MAX, MCP_CREATE_WINDOW_SECONDS
from awaitdecision_mcp.mcp_server.common import ADDS_ONLY, base_url, run_in_session
from awaitdecision_mcp.mcp_server.rate_limit import RateLimit
from awaitdecision_mcp.schemas import ExampleIn, LinkIn, QuestionCreate
from awaitdecision_mcp.services.markdown import clip
from awaitdecision_mcp.services.similarity import similar_questions

# A title counts as similar when this share of its words is found in another question's title.
DUPLICATE_SCORE = 0.6
# How much of the context the confirmation shows the user.
SUMMARY_CHARS = 300


class SaveConfirmation(BaseModel):
    """The one answer the user gives in the client's confirmation form."""

    save: bool = Field(default=False, description="Tick to save the question as open")


def validation_message(exc: ValidationError) -> str:
    return "Invalid question: " + "; ".join(
        f"{'.'.join(str(x) for x in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors(include_url=False)
    )


def rate_message(wait: float) -> str:
    return (
        f"Not saved: at most {MCP_CREATE_MAX} questions per {MCP_CREATE_WINDOW_SECONDS // 60} minutes over MCP. "
        f"Try again in {int(wait) + 1} seconds."
    )


def client_can_elicit(ctx: Context | None) -> bool:
    capabilities = ctx.client_capabilities if ctx is not None else None
    return capabilities is not None and capabilities.elicitation is not None


def similar_lines(session: Session, title: str) -> list[str]:
    found = similar_questions(session, title)
    return [f"#{x.id} {x.title} ({x.status})" for x in found if x.score >= DUPLICATE_SCORE]


def confirmation_message(body: QuestionCreate, similar: list[str]) -> str:
    summary = clip(" ".join(body.context.split()), SUMMARY_CHARS) or "(no context)"
    lines = [
        "Save this question to AwaitDecision MCP?",
        f"Title: {body.title}",
        f"Type: {body.kind}",
        f"Projects: {', '.join(body.projects)}",
        f"Summary: {summary}",
    ]
    if similar:
        lines += ["Similar questions already exist; save only if this one is different:", *similar]
    return "\n".join(lines)


async def run_in_thread[T](sessions: sessionmaker[Session], fn: Callable[[Session], T]) -> T:
    """Database work off the event loop, with a session of its own."""
    return await asyncio.to_thread(run_in_session, sessions, fn)


def register_create_question(server: MCPServer, sessions: sessionmaker[Session]) -> None:
    limit = RateLimit(MCP_CREATE_MAX, MCP_CREATE_WINDOW_SECONDS)

    @server.tool(annotations=ADDS_ONLY, structured_output=False)
    async def create_question(
        title: str,
        projects: list[str],
        user_approved: bool = False,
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
        """Save a new open question. Clients with elicitation ask the person to confirm first; others need
        user_approved=true (draft approved in chat) and not_a_duplicate=true if a similar one differs. Projects:
        existing names. context: Markdown, `path.py:42` refs. repo_path, branch: from git."""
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

        if ctx is not None and client_can_elicit(ctx):
            # The person's answer in the client is the approval. Nothing is asked when the limit would refuse anyway,
            # and a decline or cancel does not use up a slot.
            similar = await run_in_thread(sessions, lambda s: similar_lines(s, body.title))
            wait = limit.wait()
            if wait:
                raise ToolError(rate_message(wait))
            answer = await _ask_user(ctx, confirmation_message(body, similar))
            if not (isinstance(answer, AcceptedElicitation) and answer.data.save):
                raise ToolError("Not saved: the user did not confirm it in the client.")
        else:
            if not user_approved:
                raise ToolError(
                    "Not saved. Show the user the full draft in the chat, and call again with user_approved=true only "
                    "after they approve it."
                )
            if not not_a_duplicate:
                similar = await run_in_thread(sessions, lambda s: similar_lines(s, body.title))
                if similar:
                    listed = "\n".join(similar)
                    raise ToolError(
                        f"Not saved: these questions look alike:\n{listed}\nShow them to the user. If one is the "
                        "same question, add to it in the app instead. If the user confirms this one is different, "
                        "call again with not_a_duplicate=true."
                    )

        ticket = limit.take()
        if ticket is None:
            raise ToolError(rate_message(limit.wait()))
        link_base = base_url(ctx)

        def save(session: Session) -> str:
            try:
                saved = api_create_question(body, session)
            except Exception:
                limit.give_back(ticket)
                raise
            return f"Saved #{saved.id} {saved.title} ({saved.kind}, open): {link_base}/#id={saved.id}"

        return await run_in_thread(sessions, save)


async def _ask_user(ctx: Context, message: str):
    try:
        return await ctx.elicit(message, SaveConfirmation)
    except MCPError as exc:
        raise ToolError(f"Not saved: the client could not ask the user ({exc.error.message}).") from None
