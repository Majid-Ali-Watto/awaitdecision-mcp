"""``python -m awaitdecision_mcp`` (or the ``awaitdecision-mcp`` command) starts the app."""

import argparse
import ipaddress
import sys

import uvicorn

LOOPBACK_NAMES = ("localhost",)


def is_loopback(host: str) -> bool:
    if host.lower() in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser(prog="awaitdecision-mcp", description="Start the AwaitDecision MCP app.")
    parser.add_argument(
        "--host", default="127.0.0.1", help="Address to listen on (default: 127.0.0.1, this machine only)"
    )
    parser.add_argument("--port", type=int, default=8077)
    parser.add_argument("--reload", action="store_true", help="Restart when the code changes (development)")
    args = parser.parse_args()
    if not is_loopback(args.host):
        # The Host check does not help here: any machine that can reach the port can send "Host: localhost".
        print(
            f"Warning: listening on {args.host}. The app has no login, so anyone who can reach this address can read, "
            "change and delete every question. Put it behind a reverse proxy with authentication instead.",
            file=sys.stderr,
        )
    uvicorn.run("awaitdecision_mcp.main:create_app", factory=True, host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
