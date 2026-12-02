---
name: review
description: >-
  Run a scoped, multi-lens code review on uncommitted changes with duplicate merging and
  evidence-quoting verifiers. Blocking CRITICAL and MAJOR findings require line-quoted
  verification; MINOR findings return as notes. Triggered by /review.
---

# /review — Evidence-Verified Code Review

Resolve `<plugin_root>` as two directories above this `SKILL.md` file
(`<plugin_root>/skills/review/SKILL.md`) and `<repo>` as the repository's absolute root path.

## Steps

1. Call `run_workflow` with:
   - `ScriptPath`: `"<plugin_root>/skills/review/workflow.py"`
   - `Description`: `"Review uncommitted changes"`
   - `Args`:
     ```json
     {
       "repo": "<repo>",
       "plugin_root": "<plugin_root>",
       "base": "HEAD",
       "context": "<optional intent or summary of the change>"
     }
     ```
     Optional `Args` fields: `paths` (array of repo-relative paths to restrict scope),
     `verifiers` (votes for `CRITICAL` and security `MAJOR`, default `3`), `max_agents` (default `25`),
     `judge_model` (default `"inherit"`), `worker_model` (default `"flash"`),
     `judge_effort`, `worker_effort`, `judge_fallback` (default `"pro"`).
2. Wait for the workflow completion notification, then parse the JSON in `Output:`.
3. Report:
   - `summary`, `scope.risk`, and `scope.files`
   - `confirmed` blocking findings (`id`, `severity`, `file`, `line`, `title`, `failure_scenario`, `fix`, `votes`)
   - `unverified` findings (if any lacked an evidence-backed majority)
   - `notes` (`MINOR` non-blocking items) and `refuted` count
   - `agents_used`, `tiers`, and `lens_stats`

Do not modify files during `/review` unless the user asks you to fix the confirmed findings.
