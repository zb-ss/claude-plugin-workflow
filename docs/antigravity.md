# Antigravity (`agy`) Build

The repository ships a self-contained Antigravity plugin under [`antigravity/`](../antigravity/README.md)
alongside the Claude Code plugin at the repository root. Both builds share the same 11 role
agent rubrics, risk classifier, public-repo scrub engine, and demo recorder harness.

## Installation

Install from a local clone (or symlink into `~/.gemini/config/plugins/workflow`):

```bash
agy plugin install ./antigravity
```

Validate with strict checks:

```bash
agy plugin validate ./antigravity --strict
```

Run `/setup` inside `agy` to verify your scrub denylist (`CLAUDE_WORKFLOW_SCRUB_DENYLIST`),
browser automation MCP server (`playwright` or `chrome-devtools`), and demo recorder dependencies.

## How it maps to Antigravity

| Capability | Claude Code build (root) | Antigravity build (`antigravity/`) |
|---|---|---|
| **Saved workflows** | `workflows/{plan,implement,review}.js` | `antigravity/skills/{plan,implement,review}/workflow.py` (`run_workflow`) |
| **Role agents** | `workflow:<name>` (`agents/*.md`) | `workflow-<name>` (`antigravity/agents/workflow-*.md`) |
| **Judge tier** | `fable` (fallback `opus`) | `inherit` (fallback `pro`, configurable via `judge_model` / `judge_fallback`) |
| **Worker tier** | `sonnet` | `flash` (upgrades to `pro` on `careful` / `judge_effort: "xhigh"`) |
| **Mechanical tier** | `haiku` | `flash_lite` |
| **Scrub gate** | `hooks/hooks.json` (`Bash`, `mcp__github__*`) | `antigravity/hooks.json` (`run_command`, `call_mcp_tool` for `github`) |
| **Status line** | `statusline/statusline.js` | Not applicable (`agy` has no status-line hook) |

## Commands

- `/do <task>` — end-to-end plan, questions, confirmation, implementation, verified review, browser check, sign-off, and demo video.
- `/plan <task>` — parallel read-only exploration and architect plan.
- `/implement` — execute a structured plan from `/plan`.
- `/review` — scoped code review with duplicate merging and line-quoting verifiers.
- `/verify` — build, type, lint, test, security, and diff verification loop.
- `/record-demo` — record an `.mp4` + `.srt` feature demo.
- `/setup` — verify configuration, browser MCP, and recorder dependencies.

Workflow arguments and result JSON schemas match the [Saved workflows reference](workflows.md),
with an additional `tiers` object (`{ judge, worker, mechanical }`) recording the resolved
Antigravity model tiers.

## Updating shared files

Because subfolder installs (`.../tree/main/antigravity`) fetch only `antigravity/`, shared
files from `agents/`, `lib/`, `hooks/scrub-guard.js`, `skills/record-demo/`, and
`workflows-agy/` are synced into `antigravity/` by `scripts/build-agy.js`:

```bash
node scripts/build-agy.js
node tests/run-tests.js
```

The test suite runs `build-agy.js --check` so shared sources and `antigravity/` cannot drift.
