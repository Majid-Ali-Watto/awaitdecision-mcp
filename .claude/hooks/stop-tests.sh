#!/bin/sh
# Stop hook: block "done" while the test suite fails. Runs only when src/ or tests/ have uncommitted changes.
input=$(cat)
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
[ -n "$(git status --porcelain -- src tests)" ] || exit 0
out=$(uv run -q pytest -q -x -p no:warnings --tb=short 2>&1) && exit 0
fails=$(printf '%s\n' "$out" | tail -30)
# Second stop in a row: let Claude stop (no loop), but tell the user.
if [ "$(printf '%s' "$input" | jq -r '.stop_hook_active // false')" = true ]; then
    jq -n --arg m "Tests still fail after one retry: $(printf '%s\n' "$out" | tail -1)" '{systemMessage: $m}'
    exit 0
fi
printf 'The test suite fails. Fix it (or report the failure plainly) before finishing:\n%s\n' "$fails" >&2
exit 2
