from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints, model_validator

Status = Literal["open", "discussing", "done"]
Priority = Literal["low", "normal", "high"]
Source = Literal["user", "claude"]
# Each kind has its own section: questions need a decision, suggestions propose something, improvements fix something.
Kind = Literal["question", "suggestion", "improvement"]
KINDS: tuple[str, ...] = ("question", "suggestion", "improvement")

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50_000)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
# An absolute path (or empty): it becomes a vscode://file link, where a relative path would change which handler
# opens it.
ABSOLUTE_PATH = r"^(/[^\x00-\x1f]*|[A-Za-z]:[\\/][^\x00-\x1f]*)?$"
RepoPath = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500, pattern=ABSOLUTE_PATH)]
Branch = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
# Only web links: a link is shown as a clickable href, so javascript: and data: URLs must never get in.
Url = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000, pattern=r"^https?://[^\s]+$")]
NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]
QuestionId = Annotated[int, Field(ge=1)]

# SQLite keeps no time zone; every stored time is UTC.
UtcDatetime = Annotated[datetime, PlainSerializer(lambda d: (d if d.tzinfo else d.replace(tzinfo=UTC)).isoformat())]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectCreate(InputModel):
    name: Name
    color: Color = "#6366f1"


class ProjectUpdate(InputModel):
    name: Name | None = None
    color: Color | None = None


class ProjectOut(BaseModel):
    id: int
    name: str
    color: str
    open_count: int
    total_count: int


class ProjectRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str


class Summary(BaseModel):
    open_count: int
    total_count: int
    hybrid_open_count: int
    hybrid_total_count: int
    stale_count: int
    overdue_count: int
    decided_count: int
    trash_count: int
    stale_days: int
    kind_counts: dict[str, int] = Field(description="Items not done yet, per kind, whatever the kind filter.")


class TopicOut(BaseModel):
    name: str
    count: int


class AskedToOut(BaseModel):
    name: str
    open_count: int
    total_count: int


class ExampleIn(InputModel):
    label: ShortText = ""
    content: Annotated[str, StringConstraints(min_length=1, max_length=20_000)]


class ExampleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    content: str


class LinkIn(InputModel):
    label: ShortText = ""
    url: Url


class LinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    url: str


class NoteIn(InputModel):
    body: NoteText


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    body: str
    created_at: UtcDatetime


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    content_type: str
    size: int
    created_at: UtcDatetime


class ChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    at: UtcDatetime
    field: str
    old: str
    new: str


class QuestionRef(BaseModel):
    """Another question this one points at, with enough to show it without loading it."""

    id: int
    title: str
    status: Status


class SimilarQuestion(QuestionRef):
    decision: str
    score: float = Field(description="Share of the title's words found in this question's title, 0 to 1.")


class QuestionCreate(InputModel):
    title: Title
    context: LongText = ""
    projects: list[Name] = Field(min_length=1, max_length=10, description="Names of existing projects.")
    topics: list[Name] = Field(default_factory=list, max_length=20, description="New topic names are created.")
    examples: list[ExampleIn] = Field(default_factory=list, max_length=50)
    kind: Kind = "question"
    status: Status = "open"
    priority: Priority = "normal"
    asked_to: ShortText = ""
    decision: LongText = ""
    source: Source = "user"
    repo_path: RepoPath = Field(default="", description="Absolute path of the repository the question came from.")
    branch: Branch = Field(default="", description="Git branch checked out there when the question was asked.")
    due_date: date | None = Field(default=None, description="The day an answer is needed by.")
    links: list[LinkIn] = Field(default_factory=list, max_length=20)
    blocked_by: list[QuestionId] = Field(
        default_factory=list, max_length=20, description="Questions that must be decided first."
    )
    duplicate_of: QuestionId | None = Field(default=None, description="The question this one repeats.")


class QuestionUpdate(InputModel):
    """Only the fields sent are changed; a list that is sent replaces the stored one."""

    title: Title | None = None
    context: LongText | None = None
    projects: list[Name] | None = Field(default=None, min_length=1, max_length=10)
    topics: list[Name] | None = Field(default=None, max_length=20)
    examples: list[ExampleIn] | None = Field(default=None, max_length=50)
    kind: Kind | None = None
    status: Status | None = None
    priority: Priority | None = None
    asked_to: ShortText | None = None
    decision: LongText | None = None
    repo_path: RepoPath | None = None
    branch: Branch | None = None
    due_date: date | None = None
    links: list[LinkIn] | None = Field(default=None, max_length=20)
    blocked_by: list[QuestionId] | None = Field(default=None, max_length=20)
    duplicate_of: QuestionId | None = None


QuestionIds = Annotated[list[int], Field(min_length=1, max_length=500)]


class BulkUpdate(InputModel):
    """One change applied to many questions, all or none."""

    ids: QuestionIds
    status: Status | None = None
    priority: Priority | None = None
    add_topics: list[Name] = Field(default_factory=list, max_length=20)
    remove_topics: list[Name] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _has_a_change(self) -> "BulkUpdate":
        if self.status is None and self.priority is None and not self.add_topics and not self.remove_topics:
            raise ValueError("Send at least one of status, priority, add_topics or remove_topics")
        return self


class BulkIds(InputModel):
    ids: QuestionIds


class QuestionOut(BaseModel):
    id: int
    kind: Kind
    title: str
    context: str
    status: Status
    priority: Priority
    asked_to: str
    decision: str
    source: Source
    repo_path: str
    branch: str
    due_date: date | None
    projects: list[ProjectRef]
    topics: list[str]
    examples: list[ExampleOut]
    links: list[LinkOut]
    notes: list[NoteOut]
    attachments: list[AttachmentOut]
    blocked_by: list[QuestionRef]
    blocks: list[QuestionRef]
    duplicate_of: QuestionRef | None
    duplicates: list[QuestionRef]
    hybrid: bool
    blocked: bool = Field(description="At least one question it is blocked by is not done yet.")
    stale: bool = Field(description="Not done and unchanged for longer than the summary's stale_days.")
    overdue: bool = Field(description="Not done and its due date has passed.")
    created_at: UtcDatetime
    updated_at: UtcDatetime
    done_at: UtcDatetime | None


class TrashedQuestion(BaseModel):
    id: int
    kind: Kind
    title: str
    status: Status
    projects: list[ProjectRef]
    deleted_at: UtcDatetime


class QuestionList(BaseModel):
    items: list[QuestionOut]
    total: int
    status_counts: dict[str, int]
