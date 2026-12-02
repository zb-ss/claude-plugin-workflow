---
name: implement
description: >-
  Execute a structured plan from /plan: runs executors in non-overlapping dependency batches,
  writes tests, runs a scoped multi-lens review and fix loop with evidence-quoting verifiers,
  checks user-facing changes in a browser, signs off, and records a proof demo video.
---

# /implement — Plan Execution, Review Loop & Sign-Off

Resolve `<plugin_root>` as two directories above this `SKILL.md` file
(`<plugin_root>/skills/implement/SKILL.md`) and `<repo>` as the repository's absolute root path.

## Steps

1. Ensure you have a structured `plan` object from `/plan` (containing a non-empty `work_items`
   array). If the user gave plain text instead of a plan, run `/do` (or `/plan` first).
2. Call `run_workflow` with:
   - `ScriptPath`: `"<plugin_root>/skills/implement/workflow.py"`
   - `Description`: `"Implement approved plan"`
   - `Args`:
     ```json
     {
       "plan": "<the plan result object>",
       "repo": "<repo>",
       "plugin_root": "<plugin_root>"
     }
     ```
     Optional `Args` fields: `base` (`"HEAD"`), `paths`, `max_fix_rounds` (`2`), `verifiers` (`3`),
     `sign_off` (`true`), `max_agents` (`25`), `demo_skill` (`"workflow:record-demo"` or `"none"`),
     `include_optional` (`false`), `judge_model`, `worker_model`, `judge_effort`, `worker_effort`,
     `judge_fallback`.
3. Wait for the workflow completion notification, then parse the JSON in `Output:`.
4. Report `status`, `changed_files`, `tests`, `review` rounds and any remaining `open` or
   `unverified` items, `browser_check`, `sign_off`, `proof_video`, `dropped`, and `agents_used`.
   Leave all changes uncommitted for the user to review.
