from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import case, func, select

from awaitdecision_mcp.config import STALE_DAYS
from awaitdecision_mcp.database import SessionDep
from awaitdecision_mcp.models import Question, utcnow
from awaitdecision_mcp.schemas import (
    BulkIds,
    BulkUpdate,
    ChangeOut,
    Kind,
    Priority,
    QuestionCreate,
    QuestionIds,
    QuestionList,
    QuestionOut,
    QuestionUpdate,
    SimilarQuestion,
    Status,
)
from awaitdecision_mcp.services import similarity
from awaitdecision_mcp.services.history import record, snapshot, track
from awaitdecision_mcp.services.markdown import export_filename, export_markdown, question_markdown
from awaitdecision_mcp.services.questions import (
    build_examples,
    build_links,
    check_no_block_cycle,
    filters,
    get_question,
    get_questions,
    move_to_trash,
    related,
    resolve_projects,
    resolve_topics,
    serialize,
    serialize_one,
    set_status,
    unprocessable,
)

router = APIRouter(prefix="/questions", tags=["questions"])

ORDER = {
    "updated": [Question.updated_at.desc()],
    "created": [Question.created_at.desc()],
    "priority": [case({"high": 0, "normal": 1, "low": 2}, value=Question.priority), Question.updated_at.desc()],
    # Questions without a due date come after those with one.
    "due": [Question.due_date.is_(None), Question.due_date, Question.updated_at.desc()],
}


@router.get("", response_model=QuestionList)
def list_questions(
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=200, description="Words to find, all must match")] = None,
    project: int | None = None,
    hybrid: bool = False,
    topic: Annotated[str | None, Query(max_length=60)] = None,
    kind: Annotated[Kind | None, Query(description="question, suggestion or improvement; all when left out")] = None,
    status_: Annotated[Status | None, Query(alias="status")] = None,
    priority: Priority | None = None,
    asked_to: Annotated[str | None, Query(max_length=120, description="Who it was asked to; case is ignored")] = None,
    stale: Annotated[bool, Query(description=f"Not done and unchanged for {STALE_DAYS} days")] = False,
    overdue: Annotated[bool, Query(description="Not done and past its due date")] = False,
    decided: Annotated[bool, Query(description="Has a recorded decision")] = False,
    sort: Literal["updated", "created", "priority", "due"] = "updated",
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    repo_path: Annotated[str | None, Query(max_length=500, description="Repository folder, exact match")] = None,
    branch: Annotated[str | None, Query(max_length=200, description="Git branch; case is ignored")] = None,
) -> QuestionList:
    clauses = filters(
        q,
        project,
        hybrid,
        topic,
        priority,
        asked_to,
        stale,
        overdue,
        decided,
        kind,
        repo_path=repo_path,
        branch=branch,
    )

    # Counts per status ignore the status filter, so the tabs show what each one would list.
    status_counts = dict(
        session.execute(select(Question.status, func.count()).where(*clauses).group_by(Question.status)).all()
    )
    if status_:
        clauses.append(Question.status == status_)

    total = session.scalar(select(func.count()).select_from(Question).where(*clauses)) or 0
    questions = session.scalars(
        select(Question).where(*clauses).order_by(*ORDER[sort], Question.id.desc()).limit(limit).offset(offset)
    ).all()
    return QuestionList(
        items=serialize(session, questions),
        total=total,
        status_counts={s: status_counts.get(s, 0) for s in ("open", "discussing", "done")},
    )


# Declared before /{question_id}, which would otherwise take "similar" as an id.
@router.get("/similar", response_model=list[SimilarQuestion])
def similar_questions(
    session: SessionDep,
    title: Annotated[str, Query(min_length=1, max_length=300, description="The title of a question being written")],
    exclude: Annotated[int | None, Query(description="Leave out this question, e.g. the one being edited")] = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> list[SimilarQuestion]:
    """Questions whose titles share words with ``title``, most alike first: a check for duplicates before saving."""
    return similarity.similar_questions(session, title, exclude, limit)


@router.get("/{question_id}", response_model=QuestionOut)
def read_question(question_id: int, session: SessionDep) -> QuestionOut:
    return serialize_one(session, get_question(session, question_id))


@router.get("/{question_id}/markdown", response_class=PlainTextResponse)
def read_question_markdown(question_id: int, request: Request, session: SessionDep) -> PlainTextResponse:
    """The question as Markdown, for pasting into a chat or for an AI tool to read."""
    markdown = question_markdown(read_question(question_id, session), str(request.base_url))
    return PlainTextResponse(markdown, media_type="text/markdown; charset=utf-8")


@router.get("/{question_id}/history", response_model=list[ChangeOut])
def question_history(question_id: int, session: SessionDep) -> list[ChangeOut]:
    """Every recorded change to the question, oldest first. Fields hold their old and new values as text."""
    return [ChangeOut.model_validate(c) for c in get_question(session, question_id).changes]


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(body: QuestionCreate, session: SessionDep) -> QuestionOut:
    now = utcnow()
    question = Question(
        title=body.title,
        kind=body.kind,
        context=body.context,
        status=body.status,
        priority=body.priority,
        asked_to=body.asked_to,
        decision=body.decision,
        source=body.source,
        repo_path=body.repo_path,
        branch=body.branch,
        due_date=body.due_date,
        created_at=now,
        updated_at=now,
        done_at=now if body.status == "done" else None,
        projects=resolve_projects(session, body.projects),
        topics=resolve_topics(session, body.topics),
        examples=build_examples(body.examples),
        links=build_links(body.links),
        blocked_by=related(session, body.blocked_by, "blocked_by", None),
        duplicate_of=related(session, [body.duplicate_of], "duplicate_of", None)[0] if body.duplicate_of else None,
    )
    session.add(question)
    session.flush()
    record(session, question, "created", "", body.source, now)
    session.commit()
    return serialize_one(session, question)


@router.patch("/{question_id}", response_model=QuestionOut)
def update_question(question_id: int, body: QuestionUpdate, session: SessionDep) -> QuestionOut:
    """Changes only the fields sent; a list that is sent replaces the stored one."""
    question = get_question(session, question_id)
    changes = body.model_dump(exclude_unset=True)
    for field in ("projects", "topics", "examples", "links", "blocked_by", "title", "kind", "status", "priority"):
        # These cannot be cleared: null would only mean "unchanged", so it is refused to avoid surprises.
        if field in changes and changes[field] is None:
            raise unprocessable(f"'{field}' cannot be null")

    before = snapshot(question)
    now = utcnow()
    if "projects" in changes:
        question.projects = resolve_projects(session, body.projects)
    if "topics" in changes:
        question.topics = resolve_topics(session, body.topics)
    if "examples" in changes:
        question.examples = build_examples(body.examples)
    if "links" in changes:
        question.links = build_links(body.links)
    if "blocked_by" in changes:
        blockers = related(session, body.blocked_by, "blocked_by", question.id)
        check_no_block_cycle(question, blockers)
        question.blocked_by = blockers
    if "duplicate_of" in changes:
        dup = body.duplicate_of
        question.duplicate_of = related(session, [dup], "duplicate_of", question.id)[0] if dup else None
    for field in ("title", "kind", "context", "priority", "asked_to", "decision", "repo_path", "branch"):
        if field in changes:
            setattr(question, field, changes[field] if changes[field] is not None else "")
    if "due_date" in changes:
        question.due_date = body.due_date
    if "status" in changes:
        set_status(question, changes["status"], now)

    track(session, question, before, now)
    question.updated_at = now
    session.commit()
    return serialize_one(session, question)


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(question_id: int, session: SessionDep) -> Response:
    """Moves the question to the trash; restore it with POST /api/trash/restore."""
    move_to_trash(session, [get_question(session, question_id)])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/bulk/update", response_model=list[QuestionOut])
def bulk_update(body: BulkUpdate, session: SessionDep) -> list[QuestionOut]:
    """Applies one change to every listed question, all or none. Only questions that really change get a new
    updated_at and a history entry."""
    questions = get_questions(session, body.ids, for_change=True)
    added = resolve_topics(session, body.add_topics)
    removed = {t.casefold() for t in body.remove_topics}
    now = utcnow()
    for question in questions:
        before = snapshot(question)
        if body.status is not None:
            set_status(question, body.status, now)
        if body.priority is not None:
            question.priority = body.priority
        if added or removed:
            topics = [t for t in question.topics if t.name.casefold() not in removed]
            topics += [t for t in added if t not in topics]
            if len(topics) > 20:
                raise unprocessable(f"#{question.id} would have more than 20 topics")
            if set(topics) != set(question.topics):
                question.topics = sorted(topics, key=lambda t: t.name.casefold())
        if track(session, question, before, now):
            question.updated_at = now
    session.commit()
    return serialize(session, questions)


@router.post("/bulk/delete", status_code=status.HTTP_204_NO_CONTENT)
def bulk_delete(body: BulkIds, session: SessionDep) -> Response:
    """Moves the questions to the trash, all or none."""
    move_to_trash(session, get_questions(session, body.ids))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


export_router = APIRouter(prefix="/export", tags=["questions"])


@export_router.get("/markdown", response_class=PlainTextResponse)
def export_questions_markdown(
    request: Request, session: SessionDep, ids: Annotated[QuestionIds, Query()]
) -> PlainTextResponse:
    """The listed questions, in that order, as one Markdown file to download."""
    questions = serialize(session, get_questions(session, ids))
    now = utcnow()
    return PlainTextResponse(
        export_markdown(questions, str(request.base_url), now),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{export_filename(questions, now)}"'},
    )
