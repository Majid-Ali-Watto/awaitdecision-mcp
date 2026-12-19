"""The bearer token that AI tools send to the MCP endpoint (``/mcp``).

The token is ``secrets.token_urlsafe(32)``, created on first start in ``mcp-token`` next to the database (``data/`` in
the project, the user's data folder in the installed app). The file is owner-only (0600) and is created that way: it
is written under a temporary name with the mode set at creation, then linked or renamed into place, so no other user
can read it at any moment. It never goes to a log. The server reads it at start-up; after ``token --regenerate`` the
server has to be restarted to use the new one.
"""

import contextlib
import hmac
import json
import os
import secrets
from pathlib import Path

TOKEN_FILE_NAME = "mcp-token"
MCP_URL = "http://localhost:8077/mcp"
SERVER_NAME = "awaitdecision-mcp"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _read(path: Path) -> str | None:
    """The stored token, or None if there is none (missing or blank). Looser permissions are tightened."""
    try:
        token = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    with contextlib.suppress(OSError):
        if path.stat().st_mode & 0o077:
            os.chmod(path, 0o600)
    return token or None


def _write_temp(path: Path, token: str) -> Path:
    """Writes the token to a new file next to ``path``, owner-only from the moment it exists."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{secrets.token_hex(8)}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(token + "\n")
            file.flush()
            os.fsync(file.fileno())
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise
    return temp


def write_token(path: Path, token: str) -> None:
    """Replaces the token file. Readers see either the old file or the new one, never a partial one."""
    temp = _write_temp(path, token)
    try:
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise


def _publish_new(path: Path, token: str) -> bool:
    """Creates the token file only if nothing is there yet. False if another process got there first."""
    temp = _write_temp(path, token)
    try:
        os.link(temp, path)  # fails if the file exists, so two first starts cannot each keep a different token
        return True
    except FileExistsError:
        return False
    finally:
        with contextlib.suppress(OSError):
            temp.unlink()


def load_or_create_token(path: Path) -> str:
    """The stored token; on the first start a new one is created and stored."""
    token = _read(path)
    if token is not None:
        return token
    candidate = new_token()
    if not path.exists() and _publish_new(path, candidate):
        return candidate
    # Another process created it at the same moment, or the file was left empty: use what is there now.
    existing = _read(path)
    if existing is not None:
        return existing
    write_token(path, candidate)
    return candidate


def regenerate_token(path: Path) -> str:
    """Replaces the token. Anything that used the old one must be given the new one, and the server restarted."""
    token = new_token()
    write_token(path, token)
    return token


def token_matches(authorization: str | None, token: str) -> bool:
    """Whether an ``Authorization`` header carries this token as a bearer token. The comparison takes the same time
    whatever the token's content."""
    if not authorization:
        return False
    scheme, _, value = authorization.strip().partition(" ")
    if scheme.lower() != "bearer":
        return False
    return hmac.compare_digest(value.strip().encode("utf-8"), token.encode("utf-8"))


def client_configs(token: str, url: str = MCP_URL) -> tuple[str, str]:
    """The Claude Code command and the JSON ``mcpServers`` entry that register the server with the token."""
    command = (
        f'claude mcp add --transport http --scope user {SERVER_NAME} {url} --header "Authorization: Bearer {token}"'
    )
    server = {"type": "http", "url": url, "headers": {"Authorization": f"Bearer {token}"}}
    return command, json.dumps({"mcpServers": {SERVER_NAME: server}}, indent=2)
