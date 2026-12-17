"""The history of a question: one Change per field that changed, with the old and new value as text."""

from datetime import datetime

from sqlalchemy.orm import Session

from awaitdecision_mcp.models import Change, Question


def snapshot(q: Question) -> dict[str, str]:
    """Every field the history tracks, as text, so two snapshots can be compared and stored."""
    return {
        "title": q.title,
        "kind": q.kind,
        "status": q.status,
        "priority": q.priority,
        "asked_to": q.asked_to,
        "due_date": q.due_date.isoformat() if q.due_date else "",
        "projects": ", ".join(p.name for p in q.projects),
        "topics": ", ".join(t.name for t in q.topics),
        "context": q.context,
        "examples": "\n".join(f"{e.label}: {e.content}" if e.label else e.content for e in q.examples),
        "links": "\n".join(f"{x.label} {x.url}".strip() for x in q.links),
        "blocked_by": ", ".join(f"#{b.id}" for b in q.blocked_by),
        "duplicate_of": f"#{q.duplicate_of.id}" if q.duplicate_of else "",
        "decision": q.decision,
        "repo_path": q.repo_path,
        "branch": q.branch,
    }


def record(session: Session, question: Question, field: str, old: str, new: str, now: datetime) -> None:
    session.add(Change(question_id=question.id, at=now, field=field, old=old, new=new))


def track(session: Session, question: Question, before: dict[str, str], now: datetime) -> bool:
    """Records a change for each field that differs from ``before``; says whether anything changed."""
    after = snapshot(question)
    changed = [f for f in before if before[f] != after[f]]
    for field in changed:
        record(session, question, field, before[field], after[field], now)
    return bool(changed)
