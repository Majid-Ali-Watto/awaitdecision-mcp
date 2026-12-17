"""Counts and lists for the sidebar: topics, who questions were asked to, and the summary."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import and_, func, select

from awaitdecision_mcp.config import STALE_DAYS
from awaitdecision_mcp.database import SessionDep
from awaitdecision_mcp.models import Question, Topic, question_topics, utcnow
from awaitdecision_mcp.schemas import KINDS, AskedToOut, Kind, Summary, TopicOut
from awaitdecision_mcp.services.questions import IN_TRASH, LIVE, is_overdue, is_stale, project_count_subquery

router = APIRouter()


@router.get("/topics", response_model=list[TopicOut], tags=["topics"])
def list_topics(session: SessionDep) -> list[TopicOut]:
    """Topics used by at least one question outside the trash, with how many use each."""
    rows = session.execute(
        select(Topic.name, func.count(question_topics.c.question_id))
        .join(question_topics, question_topics.c.topic_id == Topic.id)
        .join(Question, and_(Question.id == question_topics.c.question_id, LIVE))
        .group_by(Topic.id)
        .order_by(Topic.name)
    ).all()
    return [TopicOut(name=name, count=count) for name, count in rows]


@router.get("/asked-to", response_model=list[AskedToOut], tags=["questions"])
def list_asked_to(session: SessionDep) -> list[AskedToOut]:
    """Who questions were asked to, grouped without regard to case, with how many still wait on each."""
    key = func.lower(Question.asked_to)
    rows = session.execute(
        select(func.min(Question.asked_to), func.count().filter(Question.status != "done"), func.count())
        .where(LIVE, Question.asked_to != "")
        .group_by(key)
        .order_by(key)
    ).all()
    return [AskedToOut(name=name, open_count=open_, total_count=total) for name, open_, total in rows]


@router.get("/summary", response_model=Summary, tags=["questions"])
def summary(
    session: SessionDep,
    kind: Annotated[
        Kind | None, Query(description="Count only this kind; kind_counts always covers every kind")
    ] = None,
) -> Summary:
    """Every count the sidebar shows, in two queries."""
    is_open = Question.status != "done"
    is_hybrid = project_count_subquery() > 1
    live = and_(LIVE, Question.kind == kind) if kind else LIVE
    row = session.execute(
        select(
            func.count(Question.id).filter(live, is_open),
            func.count(Question.id).filter(live),
            func.count(Question.id).filter(live, is_open, is_hybrid),
            func.count(Question.id).filter(live, is_hybrid),
            func.count(Question.id).filter(live, is_stale(utcnow())),
            func.count(Question.id).filter(live, is_overdue(date.today())),
            func.count(Question.id).filter(live, Question.decision != ""),
            func.count(Question.id).filter(IN_TRASH),
        )
    ).one()
    per_kind = dict(
        session.execute(select(Question.kind, func.count()).where(LIVE, is_open).group_by(Question.kind)).all()
    )
    return Summary(
        open_count=row[0],
        total_count=row[1],
        hybrid_open_count=row[2],
        hybrid_total_count=row[3],
        stale_count=row[4],
        overdue_count=row[5],
        decided_count=row[6],
        trash_count=row[7],
        stale_days=STALE_DAYS,
        kind_counts={k: per_kind.get(k, 0) for k in KINDS},
    )
