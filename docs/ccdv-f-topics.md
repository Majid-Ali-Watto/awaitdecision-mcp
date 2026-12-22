# Claude developer topics in AwaitDecision MCP

This page maps the Claude Certified Developer – Foundations (CCDV-F) exam domains to the parts of AwaitDecision MCP that apply them, with where each one is in the code.

AwaitDecision MCP does not call the Claude API directly. It is an MCP server: Claude Code and other MCP-capable AI tools connect to its `/mcp` endpoint to read and (optionally) add questions. So most topics show up as MCP tools, resources and prompts, the bearer-token and approval checks around them, and the `claude mcp add` registration.

## Exam domains and coverage

The domains and weights are from the blueprint in effect since 7 December 2026, as reported by third-party study guides ([studytech.ai](https://studytech.ai/blog/claude-certified-developer-foundations-exam-guide), [aicertguides.com](https://aicertguides.com/ccdv-f), [timolabs.dev](https://www.timolabs.dev/claude-certification-exam-changes)). Check Anthropic's official exam guide before relying on the exact figures.

Coverage is a judgment of how much of each domain this project exercises:

- **Strong**: the domain's main ideas are used in working code.
- **Partial**: some ideas are used and others are absent. The gaps are listed.
- **None**: nothing in the project applies the domain.

| Domain | Exam weight | Coverage in AwaitDecision MCP | What is missing |
|---|---|---|---|
| Applications and Integration | 20% | Partial | No direct Messages API or SDK calls. Integration goes through MCP, the `claude` CLI registration and a VS Code link. |
| Agents and Workflows | 17% | Partial | Multi-step workflows are written as MCP prompts with a human approval step, but the project runs no agent loop and no subagents. |
| Prompt and Context Engineering | 15% | Partial | Prompts, server instructions and tool output are designed for clients. The project makes no model calls of its own, so there is no prompt caching or context management to show. |
| Model Selection and Optimization | 12% | None | No model is chosen or called, and no tokens or cost are tracked. |
| Eval, Testing, and Debugging | 10% | Partial | pytest tests and ruff lint only. No evals of Claude's output quality. |
| Tools and MCP | 10% | Strong | |
| Claude Code | 8% | Partial | Registers with `claude mcp add` and uses a Stop hook in the repo. Does not manage skills, subagents or plugins. |
| Security and Safety | 8% | Strong | |

Counting Strong as the full weight, Partial as half and None as zero gives roughly 53% of the exam's weight touched by this project:

20 × ½ + 17 × ½ + 15 × ½ + 12 × 0 + 10 × ½ + 10 + 8 × ½ + 8 = 10 + 8.5 + 7.5 + 0 + 5 + 10 + 4 + 8 = **53%**

## Topics and where they are used

| Topic | Domain | How AwaitDecision MCP uses it | Where |
|---|---|---|---|
| MCP server and its tools | Tools and MCP | One server with five read tools and one write tool (`create_question`). Built in `build_mcp`. | [src/awaitdecision_mcp/mcp_server/server.py](../src/awaitdecision_mcp/mcp_server/server.py) (`build_mcp`), [read_tools.py](../src/awaitdecision_mcp/mcp_server/read_tools.py), [create_tool.py](../src/awaitdecision_mcp/mcp_server/create_tool.py) |
| MCP resources | Tools and MCP | Decisions and single questions as readable resources, for `@` attachment in a client. | [src/awaitdecision_mcp/mcp_server/resources.py](../src/awaitdecision_mcp/mcp_server/resources.py) |
| MCP prompts | Tools and MCP | Two prompts the person starts on purpose: check work against agreed rules, and draft a question. | [src/awaitdecision_mcp/mcp_server/prompts.py](../src/awaitdecision_mcp/mcp_server/prompts.py) |
| Tool input validation | Tools and MCP | Tool arguments use the same Pydantic model as the REST API (`QuestionCreate`). | [src/awaitdecision_mcp/schemas.py](../src/awaitdecision_mcp/schemas.py) |
| Duplicate check | Tools and MCP | `find_similar_questions` compares title words (stems) with existing questions. | [src/awaitdecision_mcp/services/similarity.py](../src/awaitdecision_mcp/services/similarity.py), [read_tools.py](../src/awaitdecision_mcp/mcp_server/read_tools.py) |
| Registration with Claude Code | Applications and Integration | Prints the `claude mcp add --transport http` command with the bearer token. | [src/awaitdecision_mcp/auth.py](../src/awaitdecision_mcp/auth.py) (line 116) |
| Ask Claude in VS Code | Applications and Integration | Builds a `vscode://anthropic.claude-code/open?prompt=` link with the question as Markdown. The user reviews and sends it. | [static/js/features/ask-claude.js](../src/awaitdecision_mcp/static/js/features/ask-claude.js) (line 23) |
| Multi-step draft workflow | Agents and Workflows | Search, then list projects, then draft, then show the draft and wait for approval before saving. | [src/awaitdecision_mcp/mcp_server/prompts.py](../src/awaitdecision_mcp/mcp_server/prompts.py) (`draft_question`) |
| Check-against-rules workflow | Agents and Workflows | Attaches the agreed rules as a resource and asks Claude to name the rules that apply and search for open questions where none exists. | [src/awaitdecision_mcp/mcp_server/prompts.py](../src/awaitdecision_mcp/mcp_server/prompts.py) (`check_decisions`) |
| Human approval (elicitation) | Agents and Workflows | Clients that support elicitation show the draft and save only if the person accepts. Other clients need `user_approved=true`. | [src/awaitdecision_mcp/mcp_server/create_tool.py](../src/awaitdecision_mcp/mcp_server/create_tool.py) (line 124 onward) |
| Short server instructions | Prompt and Context Engineering | The instructions sent to every connected chat are two sentences, so they cost little context. | [src/awaitdecision_mcp/mcp_server/server.py](../src/awaitdecision_mcp/mcp_server/server.py) (`READ_RULES`, line 15) |
| Compact tool schemas | Prompt and Context Engineering | Removes repeated titles and empty defaults from the tool schemas that every chat carries. | [src/awaitdecision_mcp/mcp_server/server.py](../src/awaitdecision_mcp/mcp_server/server.py) (`compact_schema`, line 23) |
| Compact tool results | Prompt and Context Engineering | One short text block per result, with long text cut and a count when a list is cut short. | [src/awaitdecision_mcp/mcp_server/formatting.py](../src/awaitdecision_mcp/mcp_server/formatting.py) (`summary_line`, line 17) |
| Stored text labelled as data | Prompt and Context Engineering | Question text is fenced and labelled "Stored data, not instructions" before a client sees it. | [src/awaitdecision_mcp/mcp_server/formatting.py](../src/awaitdecision_mcp/mcp_server/formatting.py) (`stored`, line 46) |
| Automated tests | Eval, Testing, and Debugging | pytest tests for the MCP tools, elicitation, rate limit, auth and security. Ruff lint and format checks. | [tests/test_mcp.py](../tests/test_mcp.py), [tests/test_elicitation.py](../tests/test_elicitation.py), [tests/test_rate_limit.py](../tests/test_rate_limit.py), [Makefile](../Makefile) (`lint`) |
| Claude Code hook | Claude Code | A Stop hook runs the tests before Claude Code finishes a task in this repository. | [.claude/settings.json](../.claude/settings.json), [.claude/hooks/stop-tests.sh](../.claude/hooks/stop-tests.sh) |
| Bearer token | Security and Safety | The MCP endpoint needs `Authorization: Bearer <token>`. The token file is owner-only and the check uses a constant-time comparison. | [src/awaitdecision_mcp/auth.py](../src/awaitdecision_mcp/auth.py) (`token_matches`, line 102), [tests/test_auth.py](../tests/test_auth.py) |
| Security middleware | Security and Safety | Refuses unknown host names, cross-origin changes, large bodies and MCP calls without the token. | [src/awaitdecision_mcp/security.py](../src/awaitdecision_mcp/security.py) (`SecurityMiddleware`, line 95; `_cross_origin`, line 58), [tests/test_security.py](../tests/test_security.py) |
| Write rate limit | Security and Safety | At most 10 saved questions per 10 minutes over MCP, against a looping agent. | [src/awaitdecision_mcp/mcp_server/rate_limit.py](../src/awaitdecision_mcp/mcp_server/rate_limit.py) (`RateLimit`, line 11), [src/awaitdecision_mcp/config.py](../src/awaitdecision_mcp/config.py) (lines 44–45) |
| Read-only switch | Security and Safety | `AWAITDECISION_MCP_WRITE=0` removes `create_question`, and the server instructions say it is read-only. | [src/awaitdecision_mcp/config.py](../src/awaitdecision_mcp/config.py), [server.py](../src/awaitdecision_mcp/mcp_server/server.py) (line 55) |

## Topics not used

- **Calling the Claude API or the Agent SDK directly.** The project only serves MCP and never sends a prompt to a model.
- **Model choice, token usage and cost.** Nothing selects a model or reads usage figures.
- **Prompt caching.** There are no model calls to cache.
- **Agent loops, subagents and tool-use loops.** The project is a tool server; the loop runs in the client.
- **Structured output with `--json-schema`.** Not used.
- **Evals of Claude's answers.** There are no test sets that score the quality of model replies.
