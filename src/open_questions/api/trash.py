from fastapi import APIRouter, Response, status
from sqlalchemy import select

from open_questions.config import TRASH_DAYS
from open_questions.database import SessionDep
from open_questions.models import Question
from open_questions.schemas import BulkIds, QuestionOut, TrashedQuestion
from open_questions.services.questions import IN_TRASH, get_questions, purge, restore, serialize

router = APIRouter(prefix="/trash", tags=["trash"])


@router.get(
    "",
    response_model=list[TrashedQuestion],
    description=f"Questions in the trash, most recently deleted first. They are purged after {TRASH_DAYS} days.",
)
def list_trash(session: SessionDep) -> list[TrashedQuestion]:
    questions = session.scalars(select(Question).where(IN_TRASH).order_by(Question.deleted_at.desc())).all()
    return [
        TrashedQuestion(
            id=q.id, kind=q.kind, title=q.title, status=q.status, projects=q.projects, deleted_at=q.deleted_at
        )
        for q in questions
    ]


@router.post("/restore", response_model=list[QuestionOut])
def restore_from_trash(body: BulkIds, session: SessionDep) -> list[QuestionOut]:
    """Takes the questions out of the trash, all or none."""
    questions = get_questions(session, body.ids, in_trash=True)
    restore(session, questions)
    return serialize(session, questions)


@router.post("/purge", status_code=status.HTTP_204_NO_CONTENT)
def purge_from_trash(body: BulkIds, session: SessionDep) -> Response:
    """Deletes questions in the trash for good, all or none."""
    purge(session, get_questions(session, body.ids, in_trash=True))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def empty_trash(session: SessionDep) -> Response:
    purge(session, list(session.scalars(select(Question).where(IN_TRASH))))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
