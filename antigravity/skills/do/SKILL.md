---
name: do
description: >-
  Take a task in plain words from plan to reviewed change using tiered dynamic workflows.
  Runs the plan workflow, asks open questions, implements the approved plan, verifies
  blocking review findings, runs a browser check and demo recording for user-facing work,
  and signs off. Triggered by /do or when the user asks for the full workflow pipeline.
---

# /do — End-to-End Workflow Orchestrator

You are the main session. Drive the plugin's `run_workflow` scripts for the task the user
requested; do not plan, code, or review the change yourself.

Resolve `<plugin_root>` as two directories above this `SKILL.md` file
(i.e. if this file is `<plugin_root>/skills/do/SKILL.md`, pass `<plugin_root>` as `plugin_root`
in every `Args` dict). Resolve `<repo>` as the active repository's absolute root path.

Workflows run asynchronously via `run_workflow`. After launching one, end your turn and wait
for its completion notification instead of polling, then parse the JSON printed in its `Output:`
section.

## Options from plain words

Read these from the user's request and strip option phrases from `task` before passing it on:

| The user says | Route / Args |
|---|---|
| `"plan only"`, `"just plan"`, `"don't implement"` | Run Steps 1–2, show the plan, and stop |
| `"review"`, `"review my changes"`, `"review only"` | Run Step 5 only |
| `"hard"`, `"tricky"`, `"careful"`, `"security-sensitive"` | Pass `"judge_effort": "xhigh"` (upgrades workers to `pro`) |
| `"quick"`, `"small"`, `"routine"` | Pass `"judge_effort": "medium", "worker_effort": "low"` |
| `"include optional"`, `"with the hardening"` | Pass `"include_optional": true` to implement |

Default model tiers inside every workflow:
- **Judge** (`workflow-architect`, `workflow-reviewer-deep`, `workflow-security-deep`, `workflow-completion-guard`): `inherit` (your active session model, with a single retry on `pro` if it returns nothing; override via `judge_model` or `judge_fallback`).
- **Worker** (`workflow-explorer`, `workflow-executor`, `workflow-test-writer`, `workflow-verifier`, `workflow-web-tester`): `flash`.
- **Mechanical** (`workflow-scope`, `workflow-finding-merger`): `flash_lite`.

If `${CLAUDE_WORKFLOW_STATE_DIR:-~/.claude-workflows}/preferences.json` exists and sets
`judge_fallback` or `demo_skill`, pass those values unless overridden by the user.

## Steps

1. **Plan.** Call `run_workflow`:
   - `ScriptPath`: `"<plugin_root>/skills/plan/workflow.py"`
   - `Description`: `"Plan: <short summary>"`
   - `Args`: `{"task": task, "repo": "<repo>", "plugin_root": "<plugin_root>", ...efforts}`
2. **Questions.** Parse the JSON in `Output:`. If `status == "questions"`, ask the user using
   `ask_question` (passing each item's `options` when provided, or plain text when open-ended).
   Then re-run `plan/workflow.py` with:
   `{"task": task, "repo": "<repo>", "plugin_root": "<plugin_root>", "answers": [{"question": ..., "answer": ...}], "findings": result["findings"], "explore": result["explore"], "round": result["round"] + 1, ...efforts}`.
   Repeat until `status == "plan"`. After three rounds of questions, stop and ask whether to narrow the task.
3. **Confirm.** Present the plan's `summary`, `acceptance_criteria`, and `work_items` (marking
   `optional: true` items). When `user_facing` is `true`, note that `implement` will run a browser
   check before sign-off and show `user_flows`. Ask the user whether to proceed with implementation.
   If they ask for adjustments, re-run `plan/workflow.py` with their feedback appended to `answers`.
4. **Implement.** Call `run_workflow`:
   - `ScriptPath`: `"<plugin_root>/skills/implement/workflow.py"`
   - `Description`: `"Implement: <short summary>"`
   - `Args`: `{"plan": plan_result, "repo": "<repo>", "plugin_root": "<plugin_root>", ...efforts, ...optional_flags}`
5. **Review only (when routed to review).** Call `run_workflow`:
   - `ScriptPath`: `"<plugin_root>/skills/review/workflow.py"`
   - `Description`: `"Review uncommitted changes"`
   - `Args`: `{"context": user_words, "repo": "<repo>", "plugin_root": "<plugin_root>", ...paths_and_efforts}`

## Final report

Summarise the parsed JSON result concisely:
- `status`, plus `stopped` and its reason if the workflow stopped early
- files changed (`changed_files`), or for review-only the `scope` files and `risk`
- review outcome: open findings, `unverified` findings, and `notes` count
- `sign_off`: approved or not, and any issues (or why it did not run)
- for `user_facing` tasks: `browser_check` status (`passed`, `failed`, `could_not_run`), what held, and `proof_video` status (saved file path, failure reason, or missing dependencies from `proof_video.missing` — mention `/setup` checks recorder dependencies)
- agent count (`agents_used`), `tiers` used, `lens_stats`, and any retries in `judge_fallback.used`

Never commit automatically; leave changes in the working tree for the user to review.
