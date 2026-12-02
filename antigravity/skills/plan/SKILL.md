---
name: plan
description: >-
  Explore the codebase in parallel from multiple angles, then run an architect judge to
  return either a complete implementation plan or the specific open questions blocking one.
  Use when asked to plan a non-trivial task with /plan.
---

# /plan — Parallel Exploration & Architecture Plan

Resolve `<plugin_root>` as two directories above this `SKILL.md` file
(`<plugin_root>/skills/plan/SKILL.md`) and `<repo>` as the repository's absolute root path.

## Steps

1. Call `run_workflow` with:
   - `ScriptPath`: `"<plugin_root>/skills/plan/workflow.py"`
   - `Description`: `"Plan: <short task summary>"`
   - `Args`:
     ```json
     {
       "task": "<what to build>",
       "repo": "<repo>",
       "plugin_root": "<plugin_root>"
     }
     ```
     Optional `Args` fields: `answers` (`[{"question": "...", "answer": "..."}]`), `findings`
     (from a previous round), `explore` (from a previous round), `angles`, `round`,
     `judge_model` (`inherit` | `pro` | `flash` | `flash_lite`), `worker_model`,
     `judge_effort` (`low` | `medium` | `high` | `xhigh` | `max`), `worker_effort`,
     `judge_fallback` (default `"pro"`, or `"none"`).
2. Wait for the workflow completion notification (do not poll), then parse the JSON in `Output:`.
3. If `status == "questions"`, ask the user the returned `questions` (via `ask_question` when
   `options` are present) and re-run with `answers`, `findings`, `explore`, and `round + 1`.
4. If `status == "plan"`, present the `summary`, numbered `acceptance_criteria`, `work_items`
   (flagging `optional: true`), `risks`, and `testing` notes. Do not implement unless asked.
