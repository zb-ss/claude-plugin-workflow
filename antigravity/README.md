# Workflow Plugin for Antigravity (`agy`)

Self-contained Antigravity build of `zb-ss/claude-plugin-workflow`: tiered role agents,
dynamic Python `run_workflow` scripts (`plan`, `implement`, `review`), evidence-quoting
verifiers, browser checks, demo video recording, and the public-repo scrub gate.

## Install

From a local checkout (or symlink into `~/.gemini/config/plugins/workflow`):

```bash
agy plugin install ./antigravity
```

Validate the bundle directly from the repository or GitHub URL:

```bash
agy plugin validate ./antigravity --strict
agy plugin validate https://github.com/zb-ss/claude-plugin-workflow/tree/main/antigravity --strict
```

## Skills (slash commands)

| Command | Description |
|---|---|
| `/do <task>` | Full pipeline: parallel exploration, plan, user confirmation, implementation, verified review & fix loop, browser check, sign-off, and demo video |
| `/plan <task>` | Parallel read-only exploration + architect plan (or blocking open questions) |
| `/implement` | Execute an approved plan with dependency batching, review/fix rounds, browser check, and sign-off |
| `/review` | Scoped multi-lens review (`quality` + `security`) with duplicate merging and line-quoting verifiers |
| `/verify` | Build, type, lint, test, security audit, and diff verification loop |
| `/record-demo` | Record a stakeholder `.mp4` + `.srt` walkthrough with pointer glides and captions |
| `/setup` | Check preferences, scrub denylist, browser MCP server, and demo recorder dependencies |

## Model tiers

| Tier | Agents | Default `agy` model |
|---|---|---|
| **Judge** | `workflow-architect`, `workflow-reviewer-deep`, `workflow-security-deep`, `workflow-completion-guard` | `inherit` (retries once on `pro` if no result is returned) |
| **Worker** | `workflow-explorer`, `workflow-executor`, `workflow-test-writer`, `workflow-verifier`, `workflow-web-tester` | `flash` |
| **Mechanical** | `workflow-scope`, `workflow-finding-merger` | `flash_lite` |

## Keeping `antigravity/` in sync

Shared prompt bodies (`agents/*.md`), CLI engines (`lib/*.js`), `hooks/scrub-guard.js`,
`skills/record-demo/`, and Python workflow sources (`workflows-agy/*.py`) are synced into
`antigravity/` by:

```bash
node scripts/build-agy.js
node scripts/build-agy.js --check   # exits 1 on drift (enforced by tests)
```
