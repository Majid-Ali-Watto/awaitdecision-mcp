"""``python -m open_questions`` (or the ``open-questions`` command) starts the app."""

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="open-questions", description="Start the Open Questions app.")
    parser.add_argument(
        "--host", default="127.0.0.1", help="Address to listen on (default: 127.0.0.1, this machine only)"
    )
    parser.add_argument("--port", type=int, default=8077)
    parser.add_argument("--reload", action="store_true", help="Restart when the code changes (development)")
    args = parser.parse_args()
    uvicorn.run("open_questions.main:create_app", factory=True, host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
