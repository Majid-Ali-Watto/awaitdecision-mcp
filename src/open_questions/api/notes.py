from fastapi import APIRouter, HTTPException, Response, status

from open_questions.database import SessionDep
from open_questions.models import Note, utcnow
from open_questions.schemas import NoteIn, NoteOut
from open_questions.services.questions import get_question

router = APIRouter(prefix="/questions/{question_id}/notes", tags=["notes"])


@router.post("", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def add_note(question_id: int, body: NoteIn, session: SessionDep) -> NoteOut:
    """Adds a dated note, such as what was said in a meeting. The question counts as updated."""
    question = get_question(session, question_id)
    now = utcnow()
    note = Note(body=body.body, created_at=now)
    question.notes.append(note)
    question.updated_at = now
    session.commit()
    return NoteOut.model_validate(note)


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(question_id: int, note_id: int, session: SessionDep) -> Response:
    question = get_question(session, question_id)
    note = next((n for n in question.notes if n.id == note_id), None)
    if note is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Note {note_id} not found on question {question_id}")
    question.notes.remove(note)
    question.updated_at = utcnow()
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
