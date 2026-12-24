"""Finding questions whose titles look alike, to warn before a duplicate is saved."""

import re

from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session

from awaitdecision_mcp.models import Question
from awaitdecision_mcp.schemas import SimilarQuestion
from awaitdecision_mcp.services.questions import LIVE, like

STOPWORDS = frozenset(
    "the and for are but not can was has have from this that with what when where which who will would should could "
    "does into than then them they there their about other some such only also just more most very over after before "
    "because while these those been being were your how why our any all its use used using allow allowed".split()
)
WORD = re.compile(r"\w{3,}")
STEM = 5  # words match on their first letters, so "validate" finds "validation"
CANDIDATES = 300


def title_stems(text: str) -> set[str]:
    return {w[:STEM] for w in WORD.findall(text.casefold()) if w not in STOPWORDS}


def similar_questions(
    session: Session, title: str, exclude: int | None = None, limit: int = 5
) -> list[SimilarQuestion]:
    """Questions sharing at least two significant words with ``title`` (one, if it has only one), most alike first."""
    stems = sorted(title_stems(title))
    if not stems:
        return []
    matches = [Question.title.ilike(like(s), escape="\\") for s in stems]
    clauses = [LIVE, or_(*matches)]
    if exclude is not None:
        clauses.append(Question.id != exclude)
    # The candidates with the most words in common come first, so a question sharing few words is not cut off by
    # newer ones that share only a common word.
    overlap = sum(case((m, 1), else_=0) for m in matches)
    # Only the columns needed: no relationship is loaded for the candidates.
    rows = session.execute(
        select(Question.id, Question.title, Question.status, Question.decision)
        .where(*clauses)
        .order_by(overlap.desc(), Question.updated_at.desc())
        .limit(CANDIDATES)
    ).all()
    needed = min(2, len(stems))
    found = []
    for row in rows:
        common = len(set(stems) & title_stems(row.title))
        if common >= needed:
            found.append(
                SimilarQuestion(
                    id=row.id, title=row.title, status=row.status, decision=row.decision, score=common / len(stems)
                )
            )
    found.sort(key=lambda s: (-s.score, -s.id))
    return found[:limit]
