---
name: setup
description: >-
  Check and configure the Antigravity workflow plugin: state directory, judge fallback and
  demo preferences, public-repo scrub denylist, browser automation MCP server, and demo
  recorder dependencies. Triggered by /setup.
---

# /setup — Antigravity Workflow Setup

Resolve `<plugin_root>` as two directories above this `SKILL.md` file
(`<plugin_root>/skills/setup/SKILL.md`). Never modify user configuration without asking first.

## Step 1: Preferences & scrub denylist check

Ensure the workflow state directory exists (`${CLAUDE_WORKFLOW_STATE_DIR:-~/.claude-workflows}`)
only after confirming with the user, and inspect current status (read-only):

```bash
node "<plugin_root>/lib/tier-setup.js" status
```

From the JSON output, check:
1. **Model tiers (Antigravity native):**
   - Judges (`workflow-architect`, `workflow-reviewer-deep`, `workflow-security-deep`, `workflow-completion-guard`) default to `inherit` (your active session model) and retry once on `pro` (`preferences.judge_fallback`, or `"none"` to disable).
   - Workers run on `flash`; mechanical steps (`workflow-scope`, `workflow-finding-merger`) run on `flash_lite`.
   - Ask if the user wants to customize `judge_fallback` (`pro`, `inherit`, `flash`, or `none`) or `demo_skill` (`workflow:record-demo` or `none`) in `~/.claude-workflows/preferences.json`.
2. **Scrub gate denylist (`denylist`):**
   - When `denylist.status == "unreadable"`, report `denylist.configured` and advise setting `CLAUDE_WORKFLOW_SCRUB_DENYLIST` to a readable `~/...` file path in the shell environment.
   - When `denylist.status == "not_configured"`, explain that structural secret/IP/context-file checks are active on non-private pushes and PRs, and setting `CLAUDE_WORKFLOW_SCRUB_DENYLIST` adds custom project/client denylist terms.

## Step 2: Browser automation MCP check

Check `<mcp_servers>` in your session context (or run `agy mcp list` via `run_command`) for
`playwright` or `chrome-devtools`:
- Present: report which browser MCP server is active.
- Absent: explain that user-facing tasks in `/do` and `/implement` verify flows in a real browser
  before sign-off (falling back to a local `playwright` Node package when available), and show the
  command to register Playwright MCP in `agy` so the user can run or approve it:
  ```bash
  agy mcp add playwright -- npx -y @playwright/mcp@latest
  ```

## Step 3: Demo recorder dependency check

Run the read-only recorder check:

```bash
node "<plugin_root>/skills/record-demo/deps.js" check
```

Present a `✓` / `✗` checklist of `items` (`playwright`, Chromium, `ffmpeg`) with the `install`
hint for any missing item. Note that missing recorder dependencies cause `implement` to mark
`proof_video` as `skipped` rather than failing the build.
