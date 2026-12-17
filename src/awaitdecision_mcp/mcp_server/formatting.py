"""The compact text the MCP tools answer with: every result lands in the caller's context window."""

from awaitdecision_mcp.schemas import QuestionOut

# How much text a result may carry; get_question gives the rest. The tools' docstrings repeat these numbers.
SEARCH_LIMIT, SEARCH_MAX = 20, 50
DECISIONS_LIMIT, DECISIONS_MAX = 20, 100
DECISION_CHARS = 400  # per decision in list_decisions
SIMILAR_DECISION_CHARS = 200
BLOCK_CHARS = 2000  # per context, example and note in get_question


def summary_line(q: QuestionOut) -> str:
    """One question in one line, leaving out every field that is empty."""
    facts = [q.status, q.priority] + ([q.kind] if q.kind != "question" else [])
    parts = [f"#{q.id} {q.title} ({', '.join(facts)})", ", ".join(p.name for p in q.projects)]
    if q.topics:
        parts.append("topics: " + ", ".join(q.topics))
    if q.asked_to:
        parts.append(f"asked to: {q.asked_to}")
    if q.due_date:
        parts.append(f"due {q.due_date.isoformat()}" + (" (overdue)" if q.overdue else ""))
    if q.blocked_by:
        parts.append("blocked by " + ", ".join(f"#{b.id}" for b in q.blocked_by))
    if q.duplicate_of:
        parts.append(f"duplicate of #{q.duplicate_of.id}")
    if q.branch:
        parts.append(f"branch {q.branch}")
    if q.decision:
        parts.append("decided")
    parts.append(f"updated {q.updated_at:%Y-%m-%d}")
    return " · ".join(parts)


def count_line(shown: int, total: int, noun: str) -> str:
    if total == 0:
        return f"No {noun} found."
    more = f"; narrow the search or raise `limit` to see the other {total - shown}" if shown < total else ""
    return f"{shown} of {total} {noun}{more}."
