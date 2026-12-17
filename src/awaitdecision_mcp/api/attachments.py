"""Images attached to a question. The bytes are stored in the database, so backups include them."""

import re
from pathlib import PurePath
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from awaitdecision_mcp.config import ATTACHMENT_MAX_BYTES
from awaitdecision_mcp.database import SessionDep
from awaitdecision_mcp.models import Attachment, Question, utcnow
from awaitdecision_mcp.schemas import AttachmentOut
from awaitdecision_mcp.services.history import record
from awaitdecision_mcp.services.questions import get_question

router = APIRouter(tags=["attachments"])

# Raster images only: an SVG can carry script, so it is never accepted. The bytes must match the declared type.
IMAGE_SIGNATURES = {
    "image/png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "image/gif": lambda b: b.startswith((b"GIF87a", b"GIF89a")),
    "image/webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}


def _safe_filename(name: str) -> str:
    """The last part of the name, without control characters or quotes."""
    name = PurePath(name.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f\"]", "", name).strip()
    return name[:200] or "image"


async def _read_image(request: Request) -> tuple[str, bytes]:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in IMAGE_SIGNATURES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"Send a PNG, JPEG, GIF or WebP image, not '{content_type}'"
        )
    too_big = HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The image is larger than 5 MB")
    if int(request.headers.get("content-length") or 0) > ATTACHMENT_MAX_BYTES:
        raise too_big
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > ATTACHMENT_MAX_BYTES:
            raise too_big
    if not IMAGE_SIGNATURES[content_type](bytes(data[:16])):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"The file is not a valid {content_type} image")
    return content_type, bytes(data)


@router.post("/questions/{question_id}/attachments", response_model=AttachmentOut, status_code=status.HTTP_201_CREATED)
async def add_attachment(
    question_id: int,
    request: Request,
    session: SessionDep,
    filename: Annotated[str, Query(max_length=200)] = "image",
) -> AttachmentOut:
    """Adds an image. Send its bytes as the body with Content-Type image/png, image/jpeg, image/gif or image/webp,
    up to 5 MB."""
    question = get_question(session, question_id)
    content_type, data = await _read_image(request)
    now = utcnow()
    attachment = Attachment(
        filename=_safe_filename(filename), content_type=content_type, size=len(data), data=data, created_at=now
    )
    question.attachments.append(attachment)
    record(session, question, "attachments", "", attachment.filename, now)
    question.updated_at = now
    session.commit()
    return AttachmentOut.model_validate(attachment)


def _get_attachment(session: Session, attachment_id: int) -> Attachment:
    attachment = session.get(Attachment, attachment_id)
    if attachment is None or session.get(Question, attachment.question_id).deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Attachment {attachment_id} not found")
    return attachment


@router.get("/attachments/{attachment_id}", response_class=Response)
def get_attachment(attachment_id: int, session: SessionDep) -> Response:
    attachment = _get_attachment(session, attachment_id)
    return Response(
        attachment.data,
        media_type=attachment.content_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(attachment.filename)}",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            # An attachment never changes; a new image gets a new id.
            "Cache-Control": "private, max-age=31536000, immutable",
        },
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(attachment_id: int, session: SessionDep) -> Response:
    attachment = _get_attachment(session, attachment_id)
    question = get_question(session, attachment.question_id)
    now = utcnow()
    question.attachments.remove(attachment)
    record(session, question, "attachments", attachment.filename, "", now)
    question.updated_at = now
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
