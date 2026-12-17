"""Protection for an app without a login that runs on the user's own machine.

- Host check: a web page can point its own domain at 127.0.0.1 (DNS rebinding) and then read and change everything.
  Only the allowed host names are answered.
- Origin check: a web page in the browser can send requests to localhost (CSRF). A request that changes data and
  comes from another origin is refused, by its Origin header and, as a second check, by the browser's
  ``Sec-Fetch-Site`` header.
- Size limit: a request body larger than the app ever needs is refused before it is read into memory.
- Headers: a Content-Security-Policy that allows only the app's own scripts, and headers that stop other sites from
  framing or embedding it.
"""

import json
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from awaitdecision_mcp.config import ATTACHMENT_MAX_BYTES, JSON_MAX_BYTES

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# The interactive API docs load their scripts from a CDN, so they get no Content-Security-Policy.
DOCS_PATHS = ("/docs", "/redoc")
CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        # Style attributes carry project colours (style="--c:#6366f1").
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
HEADERS = {
    b"x-content-type-options": b"nosniff",
    b"referrer-policy": b"no-referrer",
    b"x-frame-options": b"DENY",
    b"cross-origin-opener-policy": b"same-origin",
    b"cross-origin-resource-policy": b"same-origin",
}


def host_name(host: str) -> str:
    """The host without its port, lower case; IPv6 addresses keep their brackets ("[::1]")."""
    host = host.strip().lower()
    if host.startswith("["):
        return host[: host.find("]") + 1] if "]" in host else host
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def _cross_origin(headers: dict[str, str]) -> bool:
    """Whether a browser sent the request from another page than the app's own. The origin must match the Host
    header exactly, port included: another app on localhost (a dev server on port 3000) is another origin.
    Requests without these headers (curl, MCP clients) are not from a browser page."""
    origin = headers.get("origin")
    if origin is not None and urlsplit(origin).netloc.lower() != headers.get("host", "").strip().lower():
        return True
    # "same-site" is another port or subdomain of the same site; browsers send this even where they leave out Origin.
    return headers.get("sec-fetch-site") in ("cross-site", "same-site")


class _Refused(Exception):
    def __init__(self, status: int, detail: str) -> None:
        self.status = status
        self.detail = detail


async def _refuse(send: Send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


class SecurityMiddleware:
    def __init__(self, app: ASGIApp, allowed_hosts: tuple[str, ...]) -> None:
        self.app = app
        self.allowed_hosts = frozenset(host_name(h) for h in allowed_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
        path, method = scope["path"], scope["method"]

        if host_name(headers.get("host", "")) not in self.allowed_hosts:
            return await _refuse(send, 400, "Unknown host. Set AWAITDECISION_ALLOWED_HOSTS to allow it.")
        if method not in SAFE_METHODS and _cross_origin(headers):
            return await _refuse(send, 403, "Cross-origin request refused")

        limit = ATTACHMENT_MAX_BYTES + 1024 if path.endswith("/attachments") else JSON_MAX_BYTES
        if int(headers.get("content-length") or 0) > limit:
            return await _refuse(send, 413, f"Request body larger than {limit // 1024} KB")
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _Refused(413, f"Request body larger than {limit // 1024} KB")
            return message

        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                present = {k.lower() for k, _ in message.get("headers", [])}
                extra = [(k, v) for k, v in HEADERS.items() if k not in present]
                if b"content-security-policy" not in present and not path.startswith(DOCS_PATHS):
                    extra.append((b"content-security-policy", CSP.encode()))
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        try:
            await self.app(scope, limited_receive, send_with_headers)
        except _Refused as refused:
            if started:
                raise
            await _refuse(send, refused.status, refused.detail)
