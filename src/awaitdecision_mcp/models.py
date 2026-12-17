from datetime import UTC, date, datetime

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, LargeBinary, String, Table, Text
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship

from awaitdecision_mcp.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


question_projects = Table(
    "question_projects",
    Base.metadata,
    Column("question_id", ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True),
    # A project that still has questions cannot be deleted.
    Column("project_id", ForeignKey("projects.id", ondelete="RESTRICT"), primary_key=True, index=True),
)

question_topics = Table(
    "question_topics",
    Base.metadata,
    Column("question_id", ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True),
    Column("topic_id", ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True, index=True),
)

# question_id cannot be decided before blocker_id is.
question_blockers = Table(
    "question_blockers",
    Base.metadata,
    Column("question_id", ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True),
    Column("blocker_id", ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True, index=True),
)

# question_id asks the same thing as original_id. The primary key allows one original per question.
question_duplicates = Table(
    "question_duplicates",
    Base.metadata,
    Column("question_id", ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True),
    Column("original_id", ForeignKey("questions.id", ondelete="CASCADE"), index=True),
)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60, collation="NOCASE"), unique=True)
    color: Mapped[str] = mapped_column(String(7))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60, collation="NOCASE"), unique=True)


class Example(Base):
    __tablename__ = "examples"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    label: Mapped[str] = mapped_column(String(120))
    content: Mapped[str] = mapped_column(Text)


class Link(Base):
    """A ticket, pull request, document or any other web page about the question."""

    __tablename__ = "links"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    label: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2000))


class Note(Base):
    """A dated remark from the discussion, such as what was agreed in a meeting."""

    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Change(Base):
    """One field of a question changing from one value to another: the question's history."""

    __tablename__ = "changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    field: Mapped[str] = mapped_column(String(30))
    old: Mapped[str] = mapped_column(Text, default="")
    new: Mapped[str] = mapped_column(Text, default="")


class Attachment(Base):
    """An image, such as a screenshot of both sides. The bytes live in the database, so backups include them."""

    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(50))
    size: Mapped[int] = mapped_column(Integer)
    # Loaded only when the image itself is served, never with the question.
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    context: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    asked_to: Mapped[str] = mapped_column(String(120), default="")
    decision: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(20), default="user")
    # question, suggestion or improvement: each has its own section in the UI. Older rows become questions.
    kind: Mapped[str] = mapped_column(String(20), default="question", server_default="question", index=True)
    # Where the question came up: the repository folder and the git branch checked out there.
    repo_path: Mapped[str] = mapped_column(String(500), default="", server_default="")
    branch: Mapped[str] = mapped_column(String(200), default="", server_default="")
    # The day an answer is needed by, in the user's local calendar.
    due_date: Mapped[date | None] = mapped_column(Date, default=None, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, index=True)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    # Set while the question is in the trash; the API treats it as gone except for restoring or purging it.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, default=None, index=True)

    projects: Mapped[list[Project]] = relationship(secondary=question_projects, order_by=Project.name, lazy="selectin")
    topics: Mapped[list[Topic]] = relationship(secondary=question_topics, order_by=Topic.name, lazy="selectin")
    examples: Mapped[list[Example]] = relationship(
        order_by=Example.position, cascade="all, delete-orphan", lazy="selectin"
    )
    links: Mapped[list[Link]] = relationship(order_by=Link.position, cascade="all, delete-orphan", lazy="selectin")
    notes: Mapped[list[Note]] = relationship(
        order_by=(Note.created_at, Note.id), cascade="all, delete-orphan", lazy="selectin"
    )
    attachments: Mapped[list[Attachment]] = relationship(
        order_by=Attachment.id, cascade="all, delete-orphan", lazy="selectin"
    )
    changes: Mapped[list[Change]] = relationship(
        order_by=(Change.at, Change.id), cascade="all, delete-orphan", lazy="select"
    )
    # The questions this one points at, and the reverse. Lists of questions are serialized with one query for all of
    # them (services/questions.py), so these load only when a question is changed.
    blocked_by: Mapped[list["Question"]] = relationship(
        secondary=question_blockers,
        primaryjoin=lambda: Question.id == question_blockers.c.question_id,
        secondaryjoin=lambda: Question.id == question_blockers.c.blocker_id,
        back_populates="blocks",
        order_by=lambda: Question.id,
        lazy="select",
    )
    blocks: Mapped[list["Question"]] = relationship(
        secondary=question_blockers,
        primaryjoin=lambda: Question.id == question_blockers.c.blocker_id,
        secondaryjoin=lambda: Question.id == question_blockers.c.question_id,
        back_populates="blocked_by",
        order_by=lambda: Question.id,
        lazy="select",
    )
    duplicate_of: Mapped["Question | None"] = relationship(
        secondary=question_duplicates,
        primaryjoin=lambda: Question.id == question_duplicates.c.question_id,
        secondaryjoin=lambda: Question.id == question_duplicates.c.original_id,
        back_populates="duplicates",
        uselist=False,
        lazy="select",
    )
    duplicates: Mapped[list["Question"]] = relationship(
        secondary=question_duplicates,
        primaryjoin=lambda: Question.id == question_duplicates.c.original_id,
        secondaryjoin=lambda: Question.id == question_duplicates.c.question_id,
        back_populates="duplicate_of",
        order_by=lambda: Question.id,
        lazy="select",
    )
