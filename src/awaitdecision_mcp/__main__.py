"""``python -m awaitdecision_mcp`` (or the ``awaitdecision-mcp`` command) starts the app.

``awaitdecision-mcp token`` prints the MCP token and the client configs that use it; ``--regenerate`` makes a new one.
"""

import argparse
import ipaddress
import sys

import uvicorn

from awaitdecision_mcp.auth import client_configs, load_or_create_token, regenerate_token
from awaitdecision_mcp.config import STOP_TIMEOUT_SECONDS, Settings

LOOPBACK_NAMES = ("localhost",)


def is_loopback(host: str) -> bool:
    if host.lower() in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def token_main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="awaitdecision-mcp token", description="Print the token that AI tools send to the MCP endpoint."
    )
    parser.add_argument(
        "--regenerate", action="store_true", help="Make a new token; the running server must be restarted to use it"
    )
    args = parser.parse_args(argv)
    path = Settings.from_env().mcp_token_path
    token = regenerate_token(path) if args.regenerate else load_or_create_token(path)
    command, config = client_configs(token)
    print(f"Token file: {path} (owner-only). Keep it secret.\n")
    print("Claude Code (if the server is already registered, remove it first:")
    print("  claude mcp remove awaitdecision-mcp --scope user):\n")
    print(f"  {command}\n")
    print("Other clients (mcpServers entry):\n")
    print(config)
    if args.regenerate:
        print(
            "\nRestart the server (systemctl --user restart awaitdecision-mcp, or the app) for the new token to work."
        )


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["token"]:
        return token_main(argv[1:])
    parser = argparse.ArgumentParser(prog="awaitdecision-mcp", description="Start the AwaitDecision MCP app.")
    parser.add_argument(
        "--host", default="127.0.0.1", help="Address to listen on (default: 127.0.0.1, this machine only)"
    )
    parser.add_argument("--port", type=int, default=8077)
    parser.add_argument("--reload", action="store_true", help="Restart when the code changes (development)")
    args = parser.parse_args(argv)
    if not is_loopback(args.host):
        # The Host check does not help here: any machine that can reach the port can send "Host: localhost".
        print(
            f"Warning: listening on {args.host}. The app has no login, so anyone who can reach this address can read, "
            "change and delete every question. Put it behind a reverse proxy with authentication instead.",
            file=sys.stderr,
        )
    uvicorn.run(
        "awaitdecision_mcp.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        timeout_graceful_shutdown=STOP_TIMEOUT_SECONDS,
    )


if __name__ == "__main__":
    main()
