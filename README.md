# AwaitDecision MCP

A small app that runs on your own machine and keeps track of questions that need a decision before code can change. For example:

> The mobile app accepts symbols in a username, but the API refuses them. Which rule is right? The product owner has to decide.

Questions like these often end up as Markdown files in a repository, as comments in a chat, or nowhere at all. AwaitDecision MCP keeps them in one place, grouped by project, with the examples, the discussion and, in the end, the decision. AI coding tools can read it too, so they check what is still undecided before they write code.

## Features

- **Three sections:** **Questions** (need a decision), **Suggestions** (ideas for the team to consider) and **Improvements** (things that work but should be better). Each has its own place in the sidebar with an open count; every view, filter and project works inside the section you are in, or across all of them.
- **Projects:** a question belongs to one or more projects. A question in two or more is **hybrid**, and the sidebar lists hybrid questions on their own.
- **Rich text:** the context, decision and notes use a text editor with a formatting toolbar, keyboard shortcuts (Ctrl+B, Ctrl+I, Ctrl+K, Ctrl+E), lists that continue on Enter, and a preview. The text is stored as Markdown.
- **Examples:** labelled values that show how each side behaves, such as "Mobile app accepts" and "API refuses". Each example is a card you can reorder.
- **Links, notes and images:** links to tickets, pull requests or documents; dated notes from the discussion; images you paste with Ctrl+V or drop on the question.
- **Status:** a new question is `open`. Change it from the question's status menu to `discussing` or `done`. Recording a decision marks the question done.
- **Due dates and related questions:** an "answer needed by" date, the questions this one is blocked by, and the question it duplicates. While you type a new question, similar existing ones are shown with their decisions.
- **History:** every change to a question, with its old and new value.
- **Views:** Overdue, Stale (not done and unchanged for 14 days), the Decision log (every recorded decision), Waiting on (open questions by who they were asked to) and the Trash.
- **Trash:** deleting moves a question to the trash, with Undo. It can be restored for 30 days.
- **Code references:** `` `src/module/file.py:42` `` in a question opens that line in VS Code, in the repository the question came from.
- **Work on it with Claude:** "Ask Claude" opens a new Claude Code chat in VS Code with the whole question filled in. You review it and send it yourself.
- **Export:** copy or download questions as Markdown, or save them as a PDF through the browser's print dialog.
- **Select several:** change status, priority or topics of many questions at once (with Undo), export them, or delete them.
- **Search and filter:** every word must match somewhere in the question, its examples, notes, links, decision, topics or projects. Filters are kept in the URL, so a view can be bookmarked.
- **Light and dark** themes, keyboard shortcuts (press `?`), and a layout that works on narrow screens.

## Getting started

You need [uv](https://docs.astral.sh/uv/) (it installs Python and the dependencies) and, optionally, `make`.

```bash
git clone <this repository> awaitdecision-mcp
cd awaitdecision-mcp
make install    # or: uv sync
make run        # or: uv run awaitdecision-mcp
```

Open <http://localhost:8077>, create your first project with ＋ in the sidebar, then press `N` for a new question. The interactive API docs are at <http://localhost:8077/docs>.

`uv run awaitdecision-mcp --help` lists the options (`--host`, `--port`, `--reload`).

### Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `AWAITDECISION_DB_PATH` | `data/questions.db` in the project folder | The SQLite database file |
| `AWAITDECISION_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | Host names the app answers to, comma-separated |
| `AWAITDECISION_MCP_WRITE` | `1` | `1` keeps the MCP tool `create_question`; `0` removes it, leaving MCP read-only |

The MCP token is in the file `mcp-token`, next to the database (`data/` in the project, the user's data folder for the installed app). It is owner-only and stays the same across restarts.

### Make targets

| Target | What it does |
| --- | --- |
| `make install` | Install the app and its dependencies into `.venv` |
| `make run` / `make dev` | Start the app, without or with auto-reload (`PORT=9000` to change the port) |
| `make test` | Run the tests |
| `make lint` / `make format` | Check or fix code style (ruff) |
| `make check` | Lint, then test |
| `make backup` | Copy the database to `data/backups/questions-*.db` (safe while the app runs) |
| `make restore FILE=...` | Restore a backup; stop the app first. The current database is kept as `.before-restore` |
| `make open` | Open the UI in the browser |
| `make deb` | Build the Linux installer `dist/awaitdecision-mcp_<version>_amd64.deb` in Docker ([guide](docs/installers.md)) |
| `make logs` / `make status` | Follow the installed server service's log; show whether it runs |
| `make clean` | Remove caches; `data/` is kept |

The app also copies the database each time it starts (at most once an hour) and keeps the newest 10 copies as `data/backups/auto-*.db`.

### Installers (.deb and .exe)

The app can be installed like any desktop app, with nothing else to set up (no Python, uv or clone): a **.deb** for Debian and Ubuntu, and a **setup .exe** for Windows. Each user's data is then kept in `~/.local/share/awaitdecision-mcp` (Linux) or `%LOCALAPPDATA%\AwaitDecision MCP` (Windows). `make deb` builds the .deb; the GitHub workflow **Desktop packages** builds both. See [docs/installers.md](docs/installers.md).

## Security

The web UI and the REST API have no login. They are meant for your own machine, and the app listens on `127.0.0.1` only. The MCP endpoint (`/mcp`) needs a bearer token, so another program on the machine cannot read or add questions through it. The app also protects itself against web pages in your browser:

- Every request to `/mcp` must carry `Authorization: Bearer <token>`; without it, or with a wrong token, the answer is 401 and nothing runs. The token is created on the first start (see [AI tools](#ai-tools)).
- Requests for any host name other than the allowed ones are refused, so a web page cannot reach the app through its own domain (DNS rebinding).
- Requests that change data from another origin are refused (CSRF), including another app on localhost on another port.
- The database and its backups are readable by their owner only.
- Starting it on an address other than this machine (`--host 0.0.0.0`) prints a warning: it has no login.
- The UI is served with a Content-Security-Policy that allows only its own scripts, and with headers that stop other sites from framing it.
- Every text is escaped before it is shown; links accept only `http` and `https`; images must really be PNG, JPEG, GIF or WebP (never SVG) and are served sandboxed.
- Request bodies are limited (1 MB, or 5 MB for an image).

To share it with a team, put it behind a reverse proxy that adds authentication, and set `AWAITDECISION_ALLOWED_HOSTS` to the proxy's host name.

## AI tools

Any AI tool can read the questions, so it can check what is undecided, or already decided, before it proposes a rule, and save a new question once you approve it:

- **MCP** at `http://localhost:8077/mcp`, with the tools `search_questions`, `get_question`, `list_projects`, `list_decisions` (the rules agreed so far, with their text) `find_similar_questions` (a duplicate check by title) and `create_question`. It needs the bearer token. Get the token and ready-to-paste configs with `awaitdecision-mcp token` (`uv run awaitdecision-mcp token` from the project, `/usr/bin/awaitdecision-mcp token` for the .deb). On Windows the token is in `%LOCALAPPDATA%\AwaitDecision MCP\mcp-token`; put it in the configs below by hand. `awaitdecision-mcp token --regenerate` makes a new token, after which the server must be restarted. Register it once per tool, with the token in place of `<token>`:
  - Claude Code: `claude mcp add --transport http --scope user awaitdecision-mcp http://localhost:8077/mcp --header "Authorization: Bearer <token>"` (to replace an existing registration, first run `claude mcp remove awaitdecision-mcp --scope user`)
  - Codex: `[mcp_servers.awaitdecision-mcp]` with `url = "http://localhost:8077/mcp"` and `http_headers = { Authorization = "Bearer <token>" }` in `~/.codex/config.toml`
  - VS Code (Copilot), Cursor and others: an HTTP server entry with that URL and `"headers": {"Authorization": "Bearer <token>"}` in their `mcp.json`

A tool drafts the question in the chat and saves it only after you approve. `create_question` only adds: nothing over MCP changes, answers or deletes a question. It is not marked read-only, so tools like Claude Code ask you before each call (don't auto-approve it). A client that supports MCP elicitation then shows you the title, projects, a summary and any similar questions, and nothing is saved unless you accept there. Other clients need the approval flag instead, and a similar title is refused until you confirm it is different. It always saves an open question with no decision, and takes at most 10 questions per 10 minutes. It is on by default (`AWAITDECISION_MCP_WRITE=1`); set `AWAITDECISION_MCP_WRITE=0` to turn it off.

The MCP server also has **resources**, which your client attaches itself (in Claude Code: type `@` and pick one): `awaitdecision://decisions` (every agreed rule), `awaitdecision://projects/<project>/decisions` and `awaitdecision://questions/<id>`. And **prompts** you start yourself (in Claude Code: `/mcp__awaitdecision-mcp__check_decisions`): `check_decisions` checks the work in the chat against the agreed rules, which it attaches; `draft_question` walks through searching for duplicates, drafting, and saving only after you approve (not offered when `AWAITDECISION_MCP_WRITE=0`).

## API

Every request and response is JSON under `/api`; the full reference is at `/docs`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/projects` | Projects with open and total counts |
| POST | `/api/projects` | `{name, color?}` |
| PATCH | `/api/projects/{id}` | Rename or recolour |
| DELETE | `/api/projects/{id}` | Refused (409) while any question uses it, including the trash |
| GET | `/api/topics` | Topics in use, with counts |
| GET | `/api/asked-to` | Who questions were asked to, with open and total counts |
| GET | `/api/summary` | Counts: open and total, hybrid, stale, overdue, decided, in the trash (`kind` narrows them), and open per kind |
| GET | `/api/questions` | Query: `q`, `kind` (`question`, `suggestion` or `improvement`), `project` (id), `hybrid`, `topic`, `asked_to`, `repo_path` (exact folder), `branch` (case ignored), `status`, `priority`, `stale`, `overdue`, `decided`, `sort` (`updated`, `created`, `priority` or `due`), `limit`, `offset` |
| GET | `/api/questions/similar?title=...` | Questions with a similar title, most alike first (`exclude`, `limit`) |
| GET | `/api/questions/{id}` | One question |
| GET | `/api/questions/{id}/markdown` | One question as Markdown |
| GET | `/api/questions/{id}/history` | Every change, oldest first |
| POST | `/api/questions` | Create (see below) |
| PATCH | `/api/questions/{id}` | Change only the fields sent; a list that is sent replaces the stored one |
| DELETE | `/api/questions/{id}` | Move to the trash |
| POST | `/api/questions/{id}/notes` | `{body}`: add a dated note |
| DELETE | `/api/questions/{id}/notes/{note_id}` | Delete a note |
| POST | `/api/questions/{id}/attachments?filename=...` | Add an image: the body is the PNG, JPEG, GIF or WebP file (up to 5 MB) with its `Content-Type` |
| GET / DELETE | `/api/attachments/{id}` | The image itself / remove it |
| POST | `/api/questions/bulk/update` | `{ids, status?, priority?, add_topics?, remove_topics?}`: one change on many questions, all or none |
| POST | `/api/questions/bulk/delete` | `{ids}`: move many to the trash, all or none |
| GET | `/api/trash` | Questions in the trash, newest first |
| POST | `/api/trash/restore` | `{ids}`: take them out of the trash, all or none |
| POST | `/api/trash/purge` | `{ids}`: delete them for good, all or none |
| DELETE | `/api/trash` | Empty the trash |
| GET | `/api/export/markdown?ids=1&ids=2` | The questions, in that order, as a Markdown file download |

Create a question:

```bash
curl -s -X POST localhost:8077/api/questions -H 'content-type: application/json' -d '{
  "title": "Username: allow symbols such as - and . ?",
  "context": "The API refuses them in `src/users/validation.py:42`; the mobile app accepts them.",
  "projects": ["API", "Mobile app"],
  "topics": ["Validation"],
  "examples": [
    {"label": "Mobile app accepts", "content": "jane.doe-1"},
    {"label": "API refuses", "content": "422: username may contain letters and digits only"}
  ],
  "asked_to": "Product owner",
  "priority": "high",
  "due_date": "2026-12-20",
  "links": [{"label": "TICKET-123", "url": "https://tracker.example.com/browse/TICKET-123"}],
  "source": "user"
}'
```

- `projects` must name existing projects; the match ignores case. An unknown name is refused, and the error lists the known projects.
- Unknown fields are refused. `links` take only `http` and `https` URLs.
- `blocked_by` (ids) and `duplicate_of` (an id) name other questions that are not in the trash; `blocked_by` cannot form a cycle.
- `kind` is `question` (the default), `suggestion` or `improvement`; it can be changed later with PATCH.
- `source` is `user` or `claude`. Questions an AI tool saves, only after you approve them, carry a ✦ Claude badge. Send `repo_path` and `branch` to record where the question came up.

Decisions are recorded by a person in the app: open the question and set its status and decision there. AI tools never mark a question done or write a decision.

## Project layout

```
src/awaitdecision_mcp/
  main.py           create_app(): middleware, API at /api, MCP at /mcp, UI at /
  config.py         settings from the environment, and fixed limits
  security.py       host and origin checks, request size limit, security headers
  database.py       engine, SQLite settings, schema upgrades, session dependency
  models.py         tables
  schemas.py        request and response models, with limits
  api/              one router per resource: projects, questions, notes, attachments, trash, overview
  services/         the logic the routes and MCP tools share: questions, history, similarity, markdown, backup
  desktop.py        the Windows desktop app: runs the server, tray icon, opens the UI
  mcp_server/       MCP tools (reading ones, and create_question, which only adds), resources and prompts
  static/           the UI: index.html, css/ (one file per part of the page), js/ (plain ES modules, no build step)
    js/lib/         generic pieces: API calls, escaping, dates, toasts and menus, Markdown, editors
    js/core/        what the features share: constants, state, the URL, data loading, small components
    js/features/    one file per part of the page: list, drawer, editor, sidebar, export, trash…
tests/              one file per topic, on an in-memory database; shared helpers in helpers.py
desktop/            icons, and the Linux top-bar icon (linux/awaitdecision-mcp-tray), installed by the .deb
packaging/          the installers: PyInstaller spec, the .deb builder (linux/), the Inno Setup script (windows/)
docs/               guides: installers.md
```

## Development

```bash
make dev      # reloads on code changes
make check    # lint and test
```

The tests run against an in-memory database, so they never touch `data/`.

There are no migrations. On startup the app creates missing tables, columns and indexes. A new column must be nullable or have a server default. To rename, retype or drop a column, run `make backup` first and change the table by hand.

Run a single server process: SQLite in WAL mode serves one person and their AI tools easily.

## Author and contact

**Majid Ali**, Full Stack Web Developer (Islamabad, Pakistan).

- Email: [majidaliqau@gmail.com](mailto:majidaliqau@gmail.com)
- Portfolio: [majidev.netlify.app](https://majidev.netlify.app)
- LinkedIn: [majid-ali-074b97245](https://www.linkedin.com/in/majid-ali-074b97245/)
- GitHub: [@Majid-Ali-Watto](https://github.com/Majid-Ali-Watto)

Bug reports and ideas: [open an issue](https://github.com/Majid-Ali-Watto/awaitdecision-mcp/issues).

## License

[MIT](LICENSE)
