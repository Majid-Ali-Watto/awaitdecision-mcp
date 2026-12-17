"""MCP server, so any MCP-capable AI tool (Claude Code, Cursor, Codex, Gemini CLI, Copilot) can look up questions
and save new ones. It is served by the same app at ``/mcp`` (streamable HTTP).

Writing is limited to one tool, ``create_question``, which only adds: nothing over MCP changes, answers or deletes a
question. Its safeguards:

- It is not marked read-only, so clients that ask before a tool with side effects (Claude Code does) ask the user.
- ``user_approved`` must be true: the tool refuses until the AI tool has shown the draft and the user said yes.
- A question with a similar title is refused until the call says ``not_a_duplicate``, so a duplicate is not saved.
- It always saves an open question with no decision, marked as written by an AI tool (``source`` "claude").
- At most MCP_CREATE_MAX questions per MCP_CREATE_WINDOW_SECONDS, against a looping agent.
- ``AWAITDECISION_MCP_WRITE`` (default ``1``) keeps the tool; ``0`` removes it.
- Input goes through the same ``QuestionCreate`` model and route function as ``POST /api/questions``.

Every result lands in the caller's context window, so each tool answers with one compact text block: one line per
question, empty fields left out, long texts cut (get_question has the full text), and a count that says when a list
was cut short. ``structured_output=False`` keeps the same data from being sent a second time as ``structuredContent``.

Modules: ``server`` builds the server and its instructions, ``read_tools`` the tools that read, ``create_tool``
the one that writes, ``formatting`` the compact text the tools answer with, ``common`` what they share, and
``rate_limit`` the limit on writes.
"""

from awaitdecision_mcp.mcp_server.server import build_mcp

__all__ = ["build_mcp"]
