"""Questions as Markdown: what the UI copies and exports, what AI tools read, and what the VS Code prompt carries."""

import re
from datetime import datetime

from awaitdecision_mcp.schemas import QuestionOut, QuestionRef

STATUS_LABEL = {"open": "Open", "discussing": "Discussing", "done": "Done"}
PRIORITY_LABEL = {"high": "High", "normal": "Normal", "low": "Low"}
KIND_LABEL = {"question": "Question", "suggestion": "Suggestion", "improvement": "Improvement"}


def clip(text: str, limit: int | None) -> str:
    """``text`` cut to ``limit`` characters at a word break, with a marker saying it was cut; ``None`` keeps it all."""
    if limit is None or len(text) <= limit:
        return text
    words = text[:limit].rsplit(None, 1)  # empty when the cut part is only whitespace
    cut = words[0] if words else text[:limit]
    return f"{cut} … [cut, {len(text) - len(cut)} more characters]"


def _refs(refs: list[QuestionRef]) -> str:
    return ", ".join(f"#{r.id} {r.title} ({STATUS_LABEL[r.status]})" for r in refs)


def question_markdown(
    q: QuestionOut,
    base_url: str,
    block_limit: int | None = None,
    decision_limit: int | None = None,
    notes_limit: int | None = None,
) -> str:
    """``block_limit`` cuts the context, each example and each note to that many characters (for AI tools, whose
    context window it would fill). ``decision_limit`` cuts the decision and ``notes_limit`` keeps only the newest
    notes; a cut decision names the question's link, where the full text is. ``None`` keeps everything."""
    base = base_url.rstrip("/")
    projects = ", ".join(p.name for p in q.projects) + (" (hybrid)" if q.hybrid else "")
    facts = f"**Status:** {STATUS_LABEL[q.status]} · **Priority:** {PRIORITY_LABEL[q.priority]}"
    if q.kind != "question":
        facts = f"**Type:** {KIND_LABEL[q.kind]} · {facts}"
    if q.asked_to:
        facts += f" · **Asked to:** {q.asked_to}"
    if q.due_date:
        facts += f" · **Due:** {q.due_date.isoformat()}" + (" (overdue)" if q.overdue else "")

    lines = [f"## #{q.id} {q.title}", "", f"**Projects:** {projects}  "]
    if q.topics:
        lines.append(f"**Topics:** {', '.join(q.topics)}  ")
    lines.append(f"{facts}  ")
    if q.repo_path or q.branch:
        where = " on branch ".join(f"`{x}`" for x in (q.repo_path, q.branch) if x)
        lines.append(f"**Asked from:** {where}  ")
    for label, refs in (
        ("Duplicate of", [q.duplicate_of] if q.duplicate_of else []),
        ("Blocked by", q.blocked_by),
        ("Blocks", q.blocks),
        ("Duplicates", q.duplicates),
    ):
        if refs:
            lines.append(f"**{label}:** {_refs(refs)}  ")
    lines += [f"**Link:** {base}/#id={q.id}", ""]

    if q.context:
        lines += [clip(q.context, block_limit), ""]
    if q.links:
        lines += ["### Links", ""]
        lines += [f"- [{x.label or x.url}]({x.url})" for x in q.links]
        lines.append("")
    if q.examples:
        lines += ["### Examples", ""]
        for e in q.examples:
            if e.label:
                lines.append(f"**{e.label}**")
            content = clip(e.content, block_limit)
            # The fence is longer than any run of backticks in the content, so the content cannot close it early.
            longest = max((len(run) for run in re.findall(r"`+", content)), default=0)
            fence = "`" * max(3, longest + 1)
            lines += [fence, content, fence, ""]
    if q.attachments:
        lines += ["### Screenshots", ""]
        lines += [f"- [{a.filename}]({base}/api/attachments/{a.id})" for a in q.attachments]
        lines.append("")
    if q.notes:
        shown = q.notes if notes_limit is None else q.notes[-notes_limit:]
        lines += ["### Notes", ""]
        if len(shown) < len(q.notes):
            lines += [f"_{len(q.notes) - len(shown)} earlier notes are in the app: {base}/#id={q.id}_", ""]
        for n in shown:
            lines += [f"- **{n.created_at:%Y-%m-%d}:** " + clip(n.body, block_limit).replace("\n", "\n  ")]
        lines.append("")
    decision = q.decision
    if decision_limit is not None and len(decision) > decision_limit:
        decision = f"{clip(decision, decision_limit)} The full decision is in the app: {base}/#id={q.id}"
    lines += ["### Decision", "", decision or "_No decision yet._", ""]
    return "\n".join(lines).strip() + "\n"


def export_markdown(questions: list[QuestionOut], base_url: str, exported_at: datetime) -> str:
    """One question exports as itself; several get a heading and a list of contents first."""
    if len(questions) == 1:
        return question_markdown(questions[0], base_url)
    contents = [
        f"- #{q.id} {q.title} ({STATUS_LABEL[q.status]}, {PRIORITY_LABEL[q.priority]} priority)" for q in questions
    ]
    head = [
        "# Open questions",
        "",
        f"{len(questions)} questions, exported {exported_at:%Y-%m-%d %H:%M} UTC from {base_url.rstrip('/')}",
        "",
        *contents,
    ]
    return "\n\n---\n\n".join(["\n".join(head), *(question_markdown(q, base_url).strip() for q in questions)]) + "\n"


def export_filename(questions: list[QuestionOut], exported_at: datetime) -> str:
    if len(questions) > 1:
        return f"awaitdecision-mcp-{exported_at:%Y-%m-%d}.md"
    q = questions[0]
    slug = re.sub(r"[^a-z0-9]+", "-", q.title.lower()).strip("-")[:50].rstrip("-")
    return f"question-{q.id}{'-' + slug if slug else ''}.md"
