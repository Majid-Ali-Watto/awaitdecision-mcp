# Open Questions

A local FastAPI + SQLite app that stores questions needing a decision from another person or team before code can change, for example a rule that two services handle differently. It keeps such discussions out of the project repositories: do not write them there as Markdown files.

## Saving questions (for Claude)

- Draft the question in chat first. POST it **only after the user approves** that draft.
- The app runs at `http://localhost:8077` (`make run`). If it is not running, ask the user to start it. Do not fall back to writing an `.md` file.
- Call `GET /api/projects` first. `projects` must use existing names; the match ignores case. Create a project (`POST /api/projects`) only if the user asks for it.
- Always send `"source": "claude"`, plus `repo_path` (`git rev-parse --show-toplevel`) and `branch` (`git branch --show-current`) of the repository the question came up in.
- Put each side's value in `examples`, as `{label, content}` pairs, e.g. "Service A accepts" / "Service B refuses". Put the file and function references in `context`, written as `` `path/from/repo/root.py:42` ``: the UI turns them into VS Code links. `context`, `decision` and notes are Markdown.
- Before adding a question, search for a duplicate with `GET /api/questions/similar?title=<title>` and `GET /api/questions?q=<words>`. If one exists, propose a note (`POST /api/questions/{id}/notes`) or `duplicate_of` instead.
- Use `due_date`, `blocked_by` (ids), `duplicate_of` (id) and `links` (`{label, url}`, e.g. a ticket) when the user gives them.
- Send `"kind": "suggestion"` or `"improvement"` for an idea or an improvement rather than a question (default `question`).
- Record an answer with `PATCH /api/questions/{id}` and `{"status": "done", "decision": "..."}`.

```bash
curl -s -X POST localhost:8077/api/questions -H 'content-type: application/json' -d '{
  "title": "...", "context": "...", "projects": ["Service A", "Service B"],
  "topics": ["Validation"], "examples": [{"label": "Service B refuses", "content": "jane.doe-1"}],
  "asked_to": "Product owner", "priority": "normal", "source": "claude"}'
```

The full API is in the README and at `/docs`.

## Reading questions (any AI tool)

- MCP, read-only, streamable HTTP at `http://localhost:8077/mcp`: `search_questions`, `get_question` (Markdown), `list_projects`, `list_decisions` (agreed rules with their text) and `find_similar_questions`.
- Plain HTTP: `GET /api/questions/{id}/markdown`, and `/llms.txt` describes everything for tools that only fetch URLs.
- Writing stays on the REST API and needs the user's approval. Do not add write tools to the MCP server.

## Code

Package `src/open_questions/`, installed into `.venv` by `uv sync`; `uv run open-questions` starts it (`__main__.py`).

- `main.py`: `create_app(settings, db_url)`. On startup it backs up the database, creates missing tables, columns and indexes, and purges the trash older than 30 days. It adds `SecurityMiddleware` and gzip, serves the API at `/api`, MCP at `/mcp`, `/llms.txt`, and `static/` at `/`.
- `config.py`: `Settings.from_env()` (`OQ_DB_PATH`, `OQ_ALLOWED_HOSTS`) and the fixed limits (stale and trash days, body sizes, backups).
- `security.py`: one ASGI middleware: unknown `Host` → 400 (DNS rebinding), a write from another `Origin` → 403 (CSRF), bodies over 1 MB (5 MB for images) → 413, and security headers with a strict CSP (not on `/docs`, which loads a CDN).
- `database.py`: engine (foreign keys, WAL, `synchronous=NORMAL`, `busy_timeout`), `create_schema`, the session dependency.
- `models.py`: `Project` and `Topic` (names unique, `NOCASE`); `Question`; `Example` and `Link` (ordered by `position`); `Note`; `Attachment` (bytes in the database, `data` deferred); `Change` (the history); the many-to-many `question_projects` and `question_topics`; the self-references `question_blockers` and `question_duplicates` (one original per question).
- `schemas.py`: Pydantic input models (`extra="forbid"`, length limits) and output models. Stored times are naive UTC, serialized with `+00:00`.
- `api/`: one router per resource (`projects`, `questions` with export, `notes`, `attachments`, `trash`, `overview` for topics, asked-to and summary), joined in `api/__init__.py`. Routes stay thin; logic lives in `services/`.
- `services/questions.py`: `LIVE`/`IN_TRASH`, loading with 404s, validation (projects, topics, relations, block cycles), `filters()` for search, `serialize()` (related questions in one query per relation kind, never per question), trash. `services/history.py` (`snapshot`, `track`), `services/similarity.py`, `services/markdown.py`, `services/backup.py` (`python -m open_questions.services.backup` is `make backup`).
- `mcp_server.py`: the read-only MCP server; its tools call the route and service functions, so both give the same results.
- `static/`: `index.html`, `css/styles.css`, `js/` (plain ES modules, no build step): `app.js` (state, rendering, events), `api.js`, `util.js`, `markdown.js` (the safe renderer), `md-editor.js` (the rich text editor), `question-picker.js`, `theme.js` (loaded first; no inline script, the CSP forbids it). PDF export is the browser's print dialog on `#print-root`.

## Rules that must hold

- Each question has at least one project. Unknown project names are refused with a 422 that lists the known projects. Topics are created on first use.
- A project that still has questions, including questions in the trash, cannot be deleted (409). The foreign key is `RESTRICT`.
- `PATCH` changes only the fields sent; a list that is sent replaces the stored one. `null` is refused for `title`, `status`, `priority`, `projects`, `topics`, `examples`, `links` and `blocked_by`; it clears `due_date` and `duplicate_of`.
- Every item has a `kind`: `question` (default; older rows get it from the column's server default), `suggestion` or `improvement`. Each kind has its own sidebar section; `filters()` and `/api/summary` take `kind`, and `kind_counts` always covers every kind.
- A new question is `open` unless the request says otherwise. The UI does not show status or decision when creating; they are changed from the question's panel or the edit form.
- Every change to a tracked field (`snapshot` in `services/history.py`) is recorded as a `Change`, in PATCH and bulk update alike; so are creation, trash, restore and images. A field sent with its old value records nothing.
- Deleting moves questions to the trash (`deleted_at`). Every query and count leaves them out (`LIVE`); they are 404 everywhere except `/api/trash`, its restore and its purge.
- `blocked_by` and `duplicate_of` must name live questions other than the question itself (422), and `blocked_by` must not form a cycle. A trashed question drops out of others' relations and comes back when restored.
- Links accept only `http` and `https` URLs. Attachments accept only PNG, JPEG, GIF and WebP up to 5 MB, checked by their first bytes (never SVG), and are served with a sandboxing CSP.
- All text shown in the UI goes through `esc()` or `renderMarkdown()`, which escapes before it adds any tag and links only `http(s)` URLs. Never put unescaped data into `innerHTML`.
- `stale` (not done, unchanged for 14 days) and `overdue` (not done, `due_date` before today in the server's local date) are computed and never stored. So is hybrid (more than one project).
- `done_at` is set when the status becomes `done` and cleared when it leaves `done`. `updated_at` changes on every PATCH.
- Search matches every word in the title, context, decision, asked_to, branch, example labels and content, notes, link labels and URLs, topic names and project names. `%` and `_` match literally.
- Bulk update, bulk delete, restore and purge are all or none: one unknown id is a 404 that names it, and nothing changes. A bulk update gives a new `updated_at` only to questions it really changed.
- In the UI the selection only ever holds questions that are shown; it is trimmed after every reload, so a bulk action never reaches a hidden question.
- There are no migrations. On startup `create_schema` creates missing tables, columns and indexes, so a new column must be nullable or have a `server_default`. Renaming, retyping or dropping a column needs `make backup` and a manual change.
- Nothing in the code, tests or docs names a real project, team or company; examples use neutral names ("Service A", "Alpha", "Mobile app").

## Commands

`make install`, `make run`, `make dev` (reload), `make test`, `make lint`, `make format`, `make check`, `make backup`, `make restore FILE=...`, `make desktop-install` / `make desktop-uninstall` (Linux: user service, launcher, top-bar icon; `desktop/linux/`, guide in `docs/desktop-app.md`), `make logs`, `make status`.

Before finishing a change, run `make check`. For a UI change, also check it in the browser, in both light and dark mode.
