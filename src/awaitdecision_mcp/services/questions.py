"""Reading, validating and changing questions. The API routes and the MCP tools both go through here."""

from collections.abc import Sequence
from datetime import date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, Table, and_, func, or_, select
from sqlalchemy.orm import Session, aliased, selectinload

from awaitdecision_mcp.config import SEARCH_MAX_TERMS, STALE_DAYS, TRASH_DAYS
from awaitdecision_mcp.models import (
    Example,
    Link,
    Note,
    Project,
    Question,
    Topic,
    question_blockers,
    question_duplicates,
    question_projects,
    utcnow,
)
from awaitdecision_mcp.schemas import ExampleIn, LinkIn, QuestionOut, QuestionRef
from awaitdecision_mcp.services.history import record

LIVE = Question.deleted_at.is_(None)
IN_TRASH = Question.deleted_at.is_not(None)


def unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def naive_utc(moment: datetime) -> datetime:
    """SQLite keeps no time zone: stored times are naive UTC, while times set in this process are aware UTC."""
    return moment.replace(tzinfo=None) if moment.tzinfo else moment


def stale_cutoff(now: datetime) -> datetime:
    return naive_utc(now) - timedelta(days=STALE_DAYS)


# --- loading -------------------------------------------------------------------------------------


def get_question(session: Session, question_id: int) -> Question:
    """A question that is not in the trash, or a 404."""
    question = session.get(Question, question_id)
    if question is None or question.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Question {question_id} not found")
    return question


def get_questions(
    session: Session, ids: list[int], *, in_trash: bool = False, for_change: bool = False
) -> list[Question]:
    """The questions in the order asked, each once; a 404 names every missing id, so nothing is changed.

    Questions in the trash count as missing, unless ``in_trash`` asks for exactly those. ``for_change`` loads their
    related questions up front, which the history needs, instead of one query per question.
    """
    wanted = list(dict.fromkeys(ids))
    query = select(Question).where(Question.id.in_(wanted), IN_TRASH if in_trash else LIVE)
    if for_change:
        query = query.options(selectinload(Question.blocked_by), selectinload(Question.duplicate_of))
    found = {q.id: q for q in session.scalars(query)}
    missing = [i for i in wanted if i not in found]
    if missing:
        what = "Question(s) not in the trash" if in_trash else "Question(s) not found"
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what}: {', '.join(map(str, missing))}")
    return [found[i] for i in wanted]


# --- serializing ---------------------------------------------------------------------------------

# (output field, association table, column of the question being serialized, column of the related question)
RELATIONS: tuple[tuple[str, Table, str, str], ...] = (
    ("blocked_by", question_blockers, "question_id", "blocker_id"),
    ("blocks", question_blockers, "blocker_id", "question_id"),
    ("duplicate_of", question_duplicates, "question_id", "original_id"),
    ("duplicates", question_duplicates, "original_id", "question_id"),
)


def _related_refs(session: Session, ids: list[int]) -> dict[int, dict[str, list[QuestionRef]]]:
    """Every related question of every listed question, in four queries whatever the number of questions.

    Questions in the trash are left out, so a relation disappears while its other end is in the trash.
    """
    refs: dict[int, dict[str, list[QuestionRef]]] = {i: {name: [] for name, *_ in RELATIONS} for i in ids}
    if not ids:
        return refs
    other = aliased(Question)
    for name, table, own, theirs in RELATIONS:
        rows = session.execute(
            select(table.c[own], other.id, other.title, other.status)
            .join(other, other.id == table.c[theirs])
            .where(table.c[own].in_(ids), other.deleted_at.is_(None))
            .order_by(other.id)
        )
        for owner, rid, title, rstatus in rows:
            refs[owner][name].append(QuestionRef(id=rid, title=title, status=rstatus))
    return refs


def serialize(session: Session, questions: Sequence[Question]) -> list[QuestionOut]:
    refs = _related_refs(session, [q.id for q in questions])
    cutoff, today = stale_cutoff(utcnow()), date.today()
    columns = [c for c in Question.__table__.columns.keys() if c in QuestionOut.model_fields]
    out = []
    for q in questions:
        is_open = q.status != "done"
        related = refs[q.id]
        out.append(
            QuestionOut.model_validate(
                {
                    **{c: getattr(q, c) for c in columns},
                    "projects": q.projects,
                    "topics": [t.name for t in q.topics],
                    "examples": q.examples,
                    "links": q.links,
                    "notes": q.notes,
                    "attachments": q.attachments,
                    **related,
                    "duplicate_of": related["duplicate_of"][0] if related["duplicate_of"] else None,
                    "hybrid": len(q.projects) > 1,
                    "blocked": any(b.status != "done" for b in related["blocked_by"]),
                    "stale": is_open and naive_utc(q.updated_at) < cutoff,
                    "overdue": is_open and q.due_date is not None and q.due_date < today,
                }
            )
        )
    return out


def serialize_one(session: Session, question: Question) -> QuestionOut:
    return serialize(session, [question])[0]


# --- validating input ----------------------------------------------------------------------------


def set_status(question: Question, new_status: str, now: datetime) -> None:
    if new_status != question.status:
        question.status = new_status
        question.done_at = now if new_status == "done" else None


def resolve_projects(session: Session, names: list[str]) -> list[Project]:
    wanted = {n.casefold(): n for n in names}
    found = session.scalars(select(Project).where(func.lower(Project.name).in_(list(wanted)))).all()
    missing = set(wanted) - {p.name.casefold() for p in found}
    if missing:
        known = session.scalars(select(Project.name).order_by(Project.name)).all()
        raise unprocessable(
            f"Unknown project(s): {', '.join(sorted(wanted[m] for m in missing))}. "
            f"Known projects: {', '.join(known) or 'none yet'}."
        )
    return sorted(found, key=lambda p: p.name.casefold())


def resolve_topics(session: Session, names: list[str]) -> list[Topic]:
    """The topics by name, ignoring case; a name not used before becomes a new topic."""
    wanted = {n.casefold(): n for n in names}
    existing = session.scalars(select(Topic).where(func.lower(Topic.name).in_(list(wanted))))
    found = {t.name.casefold(): t for t in existing}
    for key, name in wanted.items():
        if key not in found:
            found[key] = Topic(name=name)
            session.add(found[key])
    return sorted(found.values(), key=lambda t: t.name.casefold())


def related(session: Session, ids: list[int], field: str, self_id: int | None) -> list[Question]:
    """Questions named by blocked_by or duplicate_of: they must exist, be out of the trash, and not be this one."""
    if self_id is not None and self_id in ids:
        raise unprocessable(f"'{field}': a question cannot point at itself")
    wanted = list(dict.fromkeys(ids))
    found = {q.id: q for q in session.scalars(select(Question).where(Question.id.in_(wanted), LIVE))}
    missing = [f"#{i}" for i in wanted if i not in found]
    if missing:
        raise unprocessable(f"'{field}': unknown question(s) {', '.join(missing)}")
    return sorted(found.values(), key=lambda q: q.id)


def check_no_block_cycle(question: Question, blockers: list[Question]) -> None:
    """A question that waits, directly or through others, on this one cannot also block it."""
    seen: set[int] = set()
    stack = list(blockers)
    while stack:
        current = stack.pop()
        if current.id == question.id:
            raise unprocessable(f"'blocked_by': #{question.id} would end up waiting on itself")
        if current.id not in seen:
            seen.add(current.id)
            stack.extend(current.blocked_by)


def build_examples(items: list[ExampleIn]) -> list[Example]:
    return [Example(position=i, label=e.label, content=e.content) for i, e in enumerate(items)]


def build_links(items: list[LinkIn]) -> list[Link]:
    return [Link(position=i, label=x.label, url=x.url) for i, x in enumerate(items)]


# --- filtering -----------------------------------------------------------------------------------


def project_count_subquery():
    return (
        select(func.count())
        .select_from(question_projects)
        .where(question_projects.c.question_id == Question.id)
        .scalar_subquery()
    )


def like(term: str) -> str:
    """A LIKE pattern that finds ``term`` anywhere, with ``%`` and ``_`` taken literally."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def is_stale(now: datetime) -> ColumnElement[bool]:
    return and_(Question.status != "done", Question.updated_at < stale_cutoff(now))


def is_overdue(today: date) -> ColumnElement[bool]:
    return and_(Question.status != "done", Question.due_date.is_not(None), Question.due_date < today)


def filters(
    q: str | None = None,
    project: int | None = None,
    hybrid: bool = False,
    topic: str | None = None,
    priority: str | None = None,
    asked_to: str | None = None,
    stale: bool = False,
    overdue: bool = False,
    decided: bool = False,
    kind: str | None = None,
    repo_path: str | None = None,
    branch: str | None = None,
) -> list[ColumnElement[bool]]:
    clauses: list[ColumnElement[bool]] = [LIVE]
    if kind:
        clauses.append(Question.kind == kind)
    if repo_path:
        clauses.append(Question.repo_path == repo_path.strip())  # the folder as stored, an exact match
    if branch:
        clauses.append(func.lower(Question.branch) == branch.strip().casefold())
    if project is not None:
        clauses.append(Question.projects.any(Project.id == project))
    if hybrid:
        clauses.append(project_count_subquery() > 1)
    if topic:
        clauses.append(Question.topics.any(func.lower(Topic.name) == topic.casefold()))
    if priority:
        clauses.append(Question.priority == priority)
    if asked_to:
        clauses.append(func.lower(Question.asked_to) == asked_to.strip().casefold())
    if stale:
        clauses.append(is_stale(utcnow()))
    if overdue:
        clauses.append(is_overdue(date.today()))
    if decided:
        clauses.append(Question.decision != "")
    # Every word must appear somewhere in the question, its examples, notes, links, topics or projects.
    for term in (q or "").split()[:SEARCH_MAX_TERMS]:
        pattern = like(term)

        def has(column, pattern: str = pattern) -> ColumnElement[bool]:
            return column.ilike(pattern, escape="\\")

        clauses.append(
            or_(
                has(Question.title),
                has(Question.context),
                has(Question.decision),
                has(Question.asked_to),
                has(Question.branch),
                Question.examples.any(or_(has(Example.label), has(Example.content))),
                Question.notes.any(has(Note.body)),
                Question.links.any(or_(has(Link.label), has(Link.url))),
                Question.topics.any(has(Topic.name)),
                Question.projects.any(has(Project.name)),
            )
        )
    return clauses


# --- trash ---------------------------------------------------------------------------------------


def move_to_trash(session: Session, questions: list[Question]) -> None:
    now = utcnow()
    for question in questions:
        question.deleted_at = now
        record(session, question, "trash", "", "moved to the trash", now)
    session.commit()


def restore(session: Session, questions: list[Question]) -> None:
    now = utcnow()
    for question in questions:
        question.deleted_at = None
        record(session, question, "trash", "moved to the trash", "", now)
    session.commit()


def purge(session: Session, questions: list[Question]) -> None:
    for question in questions:
        session.delete(question)
    session.commit()


def purge_old_trash(session: Session, now: datetime | None = None) -> int:
    """Deletes questions that have been in the trash longer than TRASH_DAYS; returns how many."""
    cutoff = naive_utc(now or utcnow()) - timedelta(days=TRASH_DAYS)
    old = list(session.scalars(select(Question).where(IN_TRASH, Question.deleted_at < cutoff)))
    purge(session, old)
    return len(old)
