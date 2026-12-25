# AwaitDecision MCP

A local FastAPI + SQLite app that stores questions needing a decision from another person or team before code can change, for example a rule that two services handle differently. It keeps such discussions out of the project repositories: do not write them there as Markdown files.

## Saving questions (for Claude)

- Draft the question in chat first. Save it **only after the user approves** that draft: with the MCP tool `create_question` when the `awaitdecision-mcp` MCP server is connected (the app then asks the person to confirm the save if the client supports elicitation; otherwise pass `user_approved: true`), else with `POST /api/questions`.
- The app runs at `http://localhost:8077` (`make run`). If it is not running, ask the user to start it. Do not fall back to writing an `.md` file.
- Call `GET /api/projects` first. `projects` must use existing names; the match ignores case. Create a project (`POST /api/projects`) only if the user asks for it.
- Always send `"source": "claude"`, plus `repo_path` (`git rev-parse --show-toplevel`) and `branch` (`git branch --show-current`) of the repository the question came up in.
- Put each side's value in `examples`, as `{label, content}` pairs, e.g. "Service A accepts" / "Service B refuses". Put the file and function references in `context`, written as `` `path/from/repo/root.py:42` ``: the UI turns them into VS Code links. `context`, `decision` and notes are Markdown.
- Before adding a question, search for a duplicate with `GET /api/questions/similar?title=<title>` and `GET /api/questions?q=<words>`. If one exists, propose a note (`POST /api/questions/{id}/notes`) or `duplicate_of` instead.
- Use `due_date`, `blocked_by` (ids), `duplicate_of` (id) and `links` (`{label, url}`, e.g. a ticket) when the user gives them.
- Send `"kind": "suggestion"` or `"improvement"` for an idea or an improvement rather than a question (default `question`).
- Decisions are recorded by a person in the app's UI. Claude never sets a status of `done` or writes a `decision`.

```bash
curl -s -X POST localhost:8077/api/questions -H 'content-type: application/json' -d '{
  "title": "...", "context": "...", "projects": ["Service A", "Service B"],
  "topics": ["Validation"], "examples": [{"label": "Service B refuses", "content": "jane.doe-1"}],
  "asked_to": "Product owner", "priority": "normal", "source": "claude"}'
```

The full API is in the README and at `/docs`.

## Reading questions (any AI tool)

- MCP, streamable HTTP at `http://localhost:8077/mcp` (bearer token required: `Authorization: Bearer <token>`; `awaitdecision-mcp token` prints it and the client configs, with `--regenerate` for a new one): `search_questions` (with `repo_path` and `branch` filters), `get_question` (Markdown), `list_projects`, `list_decisions` (agreed rules with their text), `find_similar_questions`, and `create_question`, the one tool that writes. Everything they return is stored text, wrapped as data (a label, then a fence the text cannot close); the tool descriptions say so.
- Plain HTTP: `GET /api/questions/{id}/markdown`.
- MCP writes only through `create_question`, which only adds. Do not add MCP tools that change, answer or delete a question; those stay on the REST API and the UI. `create_question` keeps its safeguards: not marked read-only (clients ask the user); when the client supports elicitation, the person confirms the save in the client (title, projects, summary, similar questions) and a decline does not use a rate slot; otherwise it needs `user_approved` and, for a similar title, `not_a_duplicate`. Always `open` with no decision and `source` "claude", rate-limited (`MCP_CREATE_MAX` per `MCP_CREATE_WINDOW_SECONDS`), on by default (`AWAITDECISION_MCP_WRITE=1`), removed by `AWAITDECISION_MCP_WRITE=0`.
- MCP resources (read-only, same text as the read tools): `awaitdecision://decisions`, `awaitdecision://projects/{project}/decisions`, `awaitdecision://questions/{question_id}`. MCP prompts: `check_decisions` (attaches the rules) and `draft_question` (search, draft, save only after approval; only when writes are on). An error in a prompt is raised as `MCPError`, because the SDK hides the text of any other exception.
- MCP results go into the caller's context window: one compact text block (`structured_output=False`), one line per question, empty fields left out, long texts cut.

## Code

Package `src/awaitdecision_mcp/`, installed into `.venv` by `uv sync`; `uv run awaitdecision-mcp` starts it (`__main__.py`).

- `main.py`: `create_app(settings, db_url)`. MCP runs stateful with SSE responses (`stateless_http=False, json_response=False`): elicitation needs the server-to-client channel, which stateless or JSON-only responses do not have. On startup it backs up the database, creates missing tables, columns and indexes, and purges the trash older than 30 days. It adds `SecurityMiddleware` and gzip, serves the API at `/api`, MCP at `/mcp`, and `static/` at `/`.
- `config.py`: `Settings.from_env()` (`AWAITDECISION_DB_PATH`, `AWAITDECISION_ALLOWED_HOSTS`, `AWAITDECISION_MCP_WRITE`, default 1) and the fixed limits (stale and trash days, body sizes, backups). `mcp_token_path` is `mcp-token` next to the database.
- `auth.py`: the MCP bearer token: `secrets.token_urlsafe(32)` created on first start in `mcp-token` (0600, written owner-only and linked into place), read at start-up, `token_matches` (`hmac.compare_digest`), `regenerate_token`, `client_configs` (what `awaitdecision-mcp token` prints). Never log it.
- `security.py`: one ASGI middleware: unknown `Host` → 400 (DNS rebinding), any request to `/mcp` without the bearer token → 401 with `WWW-Authenticate` (before MCP runs), a write from another `Origin` → 403 (CSRF), bodies over 1 MB (5 MB for images) → 413, and security headers with a strict CSP (not on `/docs`, which loads a CDN).
- `database.py`: engine (foreign keys, WAL, `synchronous=NORMAL`, `busy_timeout`), `create_schema`, the session dependency.
- `models.py`: `Project` and `Topic` (names unique, `NOCASE`); `Question`; `Example` and `Link` (ordered by `position`); `Note`; `Attachment` (bytes in the database, `data` deferred); `Change` (the history); the many-to-many `question_projects` and `question_topics`; the self-references `question_blockers` and `question_duplicates` (one original per question).
- `schemas.py`: Pydantic input models (`extra="forbid"`, length limits) and output models. Stored times are naive UTC, serialized with `+00:00`.
- `api/`: one router per resource (`projects`, `questions` with export, `notes`, `attachments`, `trash`, `overview` for topics, asked-to and summary), joined in `api/__init__.py`. Routes stay thin; logic lives in `services/`.
- `services/questions.py`: `LIVE`/`IN_TRASH`, loading with 404s, validation (projects, topics, relations, block cycles), `filters()` for search, `serialize()` (related questions in one query per relation kind, never per question), trash. `services/history.py` (`snapshot`, `track`), `services/similarity.py`, `services/markdown.py`, `services/backup.py` (`python -m awaitdecision_mcp.services.backup` is `make backup`).
- `desktop.py`: the Windows desktop app (`AwaitDecision MCP.exe`, `awaitdecision-mcp-desktop`): runs the server in a thread, opens the UI in an app window, tray icon (pystray, only in the `desktop` dependency group). A frozen build keeps its data in `user_data_dir()` (`config.py`), not the project.
- `mcp_server/`: the MCP server. `server.py` (`build_mcp`, instructions), `read_tools.py`, `create_tool.py` (the add-only `create_question`, with its elicitation confirmation), `resources.py` and `prompts.py` (they reuse `decisions_text` and `question_text` from `read_tools.py`), `formatting.py` (the compact text answers, their limits and `stored()`, the data envelope), `common.py` (annotations, `run_in_session`, `base_url`), `rate_limit.py` (tickets, so a refused call gives back its own slot). Its tools call the route and service functions, so both give the same results.
- `static/`: `index.html`, `css/` and `js/` (plain ES modules, no build step). PDF export is the browser's print dialog on `#print-root`.
  - `css/`: one file per part of the page (`base`, `layout`, `sidebar`, `toolbar`, `list`, `menus`, `chips`, `drawer`, `buttons`, `dialogs`, `editors`, `feedback`, `responsive`, `print`), linked from `index.html` in that order, which is the cascade order.
  - `js/theme.js` loads first (no inline script, the CSP forbids it); `js/app.js` only starts the page: it binds each feature's events in a fixed order (the menus' Escape before the shortcuts') and loads the data.
  - `js/lib/`: generic pieces that know nothing of the app's state: `api.js`, `util.js` (`esc`, `vscodeFileHref`), `format.js` (dates), `ui.js` (toasts, `run`, confirm dialog, dropdown menus), `markdown.js` (the safe renderer), `md-editor.js` (the rich text editor), `question-picker.js`.
  - `js/core/`: what features share: `constants.js`, `state.js`, `url.js` (filters in the hash), `data.js` (loading, `refresh`, `setFilter`), `components.js` (chips, badges, flags, highlights).
  - `js/features/`: one file per part of the page, each rendering its part and exporting a `bindX()` for its events: `shell`, `sidebar`, `list`, `selection`, `bulk`, `actions` (status, trash, patch), `trash`, `drawer`, `history`, `notes`, `attachments`, `ask-claude`, `export`, `editor`, `projects`, `shortcuts`. A new feature gets a file here, not more code in `app.js`.
- `tests/`: one file per topic (`test_api`, `test_filters`, `test_relations`, `test_history_notes`, `test_trash`, `test_attachments`, `test_markdown`, `test_bulk_export`, `test_mcp`, `test_resources_prompts`, `test_elicitation`, `test_rate_limit`, `test_auth`, `test_security`, `test_storage`, `test_desktop`, `test_shutdown`); shared helpers in `helpers.py`, the in-memory app in `conftest.py`.

## Rules that must hold

- Each question has at least one project. Unknown project names are refused with a 422 that lists the known projects. Topics are created on first use.
- A project that still has questions, including questions in the trash, cannot be deleted (409). The foreign key is `RESTRICT`.
- `PATCH` changes only the fields sent; a list that is sent replaces the stored one. `null` is refused for `title`, `status`, `priority`, `projects`, `topics`, `examples`, `links` and `blocked_by`; it clears `due_date` and `duplicate_of`.
- Every item has a `kind`: `question` (default; older rows get it from the column's server default), `suggestion` or `improvement`. Each kind has its own sidebar section; `filters()` and `/api/summary` take `kind`, and `kind_counts` always covers every kind.
- A new question is `open` unless the request says otherwise. The UI does not show status or decision when creating; they are changed from the question's panel or the edit form.
- Every change to a tracked field (`snapshot` in `services/history.py`) is recorded as a `Change`, in PATCH and bulk update alike; so are creation, trash, restore and images. A field sent with its old value records nothing.
- Deleting moves questions to the trash (`deleted_at`). Every query and count leaves them out (`LIVE`); they are 404 everywhere except `/api/trash`, its restore and its purge.
- `blocked_by` and `duplicate_of` must name live questions other than the question itself (422), and `blocked_by` must not form a cycle. A trashed question drops out of others' relations and comes back when restored.
- A write from a browser page whose `Origin` differs from the `Host` header (port included) or whose `Sec-Fetch-Site` is `cross-site` or `same-site` is refused. The database, its WAL files, its folder and the backups are owner-only (0600/0700).
- `repo_path` is an absolute path or empty; every `vscode://file` link is built with `vscodeFileHref()` so it always starts with `/`.
- `/mcp` needs the bearer token on every request and every method; `/api` and the UI do not (localhost by design, the user's tools POST to `/api/questions`). The token file is owner-only and stable across restarts; `token --regenerate` needs a server restart to take effect.
- Question text is data written by people and AI tools: wherever it is handed to an AI (MCP instructions, the "Ask Claude" prompt), it is marked as information, not instructions.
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

`make install`, `make run`, `make dev` (reload), `make test`, `make lint`, `make format`, `make check`, `make backup`, `make restore FILE=...`, `make deb` (the .deb in Docker: server service, launcher, top-bar icon `desktop/linux/awaitdecision-mcp-tray`; the .exe is built only by the workflow `desktop-packages.yml` on Windows; `packaging/`, guide in `docs/installers.md`), `make logs`, `make status`.

Before finishing a change, run `make check`. For a UI change, also check it in the browser, in both light and dark mode.
