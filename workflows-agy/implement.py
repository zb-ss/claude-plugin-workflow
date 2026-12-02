"""Antigravity dynamic workflow: implement (waves -> tests -> scoped review/verify/fix -> browser -> sign-off -> demo)."""

import json
import os
import re
from pathlib import Path
from typing import Any

META: dict[str, Any] = {
    "name": "implement",
    "description": "Execute a plan: executors per work item, tests, a scoped review whose blocking findings are verified and fixed in bounded rounds, then sign-off",
    "phases": [
        {"title": "Implement", "detail": "one executor per work item; items sharing files never run at the same time"},
        {"title": "Test", "detail": "test-writer covers the changed code, unless the plan already put tests in the work items"},
        {"title": "Scope", "detail": "resolve the reviewed files and classify the change risk, once per run"},
        {"title": "Review", "detail": "quality lens, plus the security lens unless the risk is low; later rounds see only the fixes"},
        {"title": "Merge", "detail": "group duplicate findings across lenses"},
        {"title": "Verify", "detail": "verifiers quote the line each verdict rests on"},
        {"title": "Fix", "detail": "executor fixes confirmed findings; bounded rounds"},
        {"title": "Browser check", "detail": "for a user-facing task: drive the running app through the golden path, an adjacent path and a failure case"},
        {"title": "Sign-off", "detail": "completion-guard checks requirements, build and tests"},
        {"title": "Proof video", "detail": "after a passing browser check and sign-off: record a demo with the bundled recorder or the configured skill"},
    ],
}

EXEC_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["status", "files_changed", "notes"],
    "properties": {
        "status": {"type": "string", "enum": ["done", "partial", "blocked"]},
        "files_changed": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "string"},
        "deviations": {"type": "array", "items": {"type": "string"}},
        "remaining": {"type": "array", "items": {"type": "string"}},
    },
}

TEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["test_files", "passed", "failed"],
    "properties": {
        "test_files": {"type": "array", "items": {"type": "string"}},
        "passed": {"type": "integer"},
        "failed": {"type": "integer"},
        "failures": {"type": "array", "items": {"type": "string"}},
        "gaps": {"type": "array", "items": {"type": "string"}},
    },
}

FIX_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["fixes", "files_changed"],
    "properties": {
        "fixes": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "status", "detail"],
                "properties": {
                    "id": {"type": "string"},
                    "status": {"type": "string", "enum": ["FIXED", "DISPUTE"]},
                    "detail": {"type": "string"},
                    "regions": {
                        "type": "array",
                        "description": "Every region this fix changed",
                        "items": {
                            "type": "object",
                            "required": ["file", "start_line", "end_line"],
                            "properties": {
                                "file": {"type": "string"},
                                "start_line": {"type": "integer"},
                                "end_line": {"type": "integer"},
                            },
                        },
                    },
                },
            },
        },
        "files_changed": {"type": "array", "items": {"type": "string"}, "description": "Every file you touched"},
    },
}

SIGNOFF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["approved", "issues"],
    "properties": {
        "approved": {"type": "boolean"},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["issue", "action"],
                "properties": {
                    "issue": {"type": "string"},
                    "file": {"type": "string"},
                    "action": {"type": "string"},
                },
            },
        },
    },
}

BROWSER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["status", "verified", "not_verified"],
    "properties": {
        "status": {"type": "string", "enum": ["passed", "failed", "could_not_run"]},
        "driver": {"type": "string", "description": "The browser tool used"},
        "verified": {"type": "array", "items": {"type": "string"}, "description": "What was checked and held"},
        "not_verified": {"type": "array", "items": {"type": "string"}, "description": "What could not be checked, and why"},
        "failures": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["where", "detail"],
                "properties": {"where": {"type": "string"}, "detail": {"type": "string"}},
            },
        },
        "cleanup": {"type": "string", "description": "Test records created and whether they were deleted"},
        "reason": {"type": "string", "description": "With could_not_run: why"},
    },
}

DEMO_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["status", "notes"],
    "properties": {
        "status": {"type": "string", "enum": ["recorded", "failed", "skipped"]},
        "file": {"type": "string"},
        "notes": {"type": "string"},
        "missing": {
            "type": "array",
            "items": {"type": "string"},
            "description": "With skipped: the recorder dependencies that are missing",
        },
    },
}

BUNDLED_DEMO_SKILL = "workflow:record-demo"


def args_object(raw: Any, field: str | None) -> dict[str, Any] | None:
    if not isinstance(raw, str):
        return dict(raw) if isinstance(raw, dict) else {}
    text = raw.strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {field: text} if field else None


def check_skill_name(name: str, value: Any) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not re.match(r"^[A-Za-z0-9][A-Za-z0-9:_.-]*$", value):
        raise ValueError(f"{name} must be a skill name (got {json.dumps(value)})")
    return value


def resolve_demo_skill(value: Any) -> str | None:
    name = check_skill_name("implement: demo_skill", value)
    if name is None:
        return BUNDLED_DEMO_SKILL
    if name == "none":
        return None
    return name


def resolve_demo_skill_md(skill_name: str, plugin_root: str) -> str:
    short = skill_name.split(":", 1)[1] if ":" in skill_name else skill_name
    bundled = Path(plugin_root) / "skills" / short / "SKILL.md"
    if bundled.is_file():
        return str(bundled)
    user_skill = Path.home() / ".gemini" / "antigravity-cli" / "skills" / short / "SKILL.md"
    if user_skill.is_file():
        return str(user_skill)
    return str(bundled)


def unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def batches_without_overlap(wave: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    batches: list[list[dict[str, Any]]] = []
    for item in wave:
        files = set(item.get("files") or [])
        placed = False
        for slot in batches:
            if all(not any(f in files for f in (other.get("files") or [])) for other in slot):
                slot.append(item)
                placed = True
                break
        if not placed:
            batches.append([item])
    return batches


# {{SHARED_REVIEW_CORE}}


async def run_implement(raw_args: Any) -> dict[str, Any]:
    inp = args_object(raw_args, None)
    if inp is None:
        raise ValueError(
            "implement: needs the plan result from /plan as args.plan, not plain text. "
            "To go from a task in plain words to a change, use /do."
        )

    raw_plan = inp.get("plan")
    plan_obj = raw_plan.get("plan") if isinstance(raw_plan, dict) and isinstance(raw_plan.get("plan"), dict) else raw_plan
    task = raw_plan.get("task") if isinstance(raw_plan, dict) and isinstance(raw_plan.get("task"), str) else ""
    if not isinstance(plan_obj, dict) or not isinstance(plan_obj.get("work_items"), list) or len(plan_obj["work_items"]) == 0:
        raise ValueError("implement: args.plan with a non-empty work_items array is required")

    repo = str(inp.get("repo") or ".")
    base = str(inp.get("base") or "HEAD")
    raw_paths = inp.get("paths")
    paths = [str(p) for p in raw_paths if p] if isinstance(raw_paths, list) else []
    max_fix_rounds = 2 if inp.get("max_fix_rounds") is None else int(inp["max_fix_rounds"])
    verifiers = max(1, int(inp.get("verifiers") or 3))
    sign_off_enabled = inp.get("sign_off") is not False
    user_facing = plan_obj.get("user_facing") is True
    demo_skill = resolve_demo_skill(inp.get("demo_skill"))
    reserve = (1 if sign_off_enabled else 0) + (1 if user_facing else 0) + (1 if (user_facing and demo_skill) else 0)
    max_agents = max(reserve + 1, int(inp.get("max_agents") or 25))
    include_optional = inp.get("include_optional") is True
    plugin_root = resolve_plugin_root(inp, repo)

    dropped: list[dict[str, str]] = []

    def drop(what: str, why: str) -> None:
        dropped.append({"what": what, "why": why})
        log(f"dropped: {what} ({why})")

    efforts = {
        "judge": check_effort("implement: judge_effort", inp.get("judge_effort")),
        "worker": check_effort("implement: worker_effort", inp.get("worker_effort")),
    }
    models = resolve_models("implement", inp, efforts)
    fallback = check_fallback("implement: judge_fallback", inp.get("judge_fallback"), models["judge"])
    spawn, state = make_spawner(max_agents, reserve, models, fallback)

    criteria_lines = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(plan_obj.get("acceptance_criteria") or []))
    task_header = f"Original task (for exact text and values; your work item sets the scope):\n{task}\n\n" if task else ""
    plan_block = (
        f"Repository: {repo}\n"
        f"{task_header}"
        f"Plan summary: {plan_obj.get('summary') or '(none)'}\n"
        f"Acceptance criteria:\n{criteria_lines}"
    )

    # ---------------------------------------------------------------- Implement
    phase("Implement")
    all_items: list[dict[str, Any]] = plan_obj["work_items"]
    skipped_optional = [] if include_optional else [it for it in all_items if it.get("optional") is True]
    if skipped_optional:
        log(
            f"skipping optional items {', '.join(str(i['id']) for i in skipped_optional)} "
            "(pass include_optional: true to build them)"
        )
    skipped_ids = {id(it) for it in skipped_optional}
    items = [it for it in all_items if id(it) not in skipped_ids]
    ids = {it["id"] for it in all_items}
    for it in items:
        for dep in it.get("depends_on") or []:
            if dep not in ids:
                log(f"item {it['id']}: unknown dependency {dep} ignored")

    done_ids: set[str] = {it["id"] for it in skipped_optional}
    item_results: dict[str, Any] = {}
    pending = list(items)

    async def exec_item(it: dict[str, Any]) -> Any:
        return await spawn(
            f"{plan_block}\n\nYour work item (JSON):\n{json.dumps(it, indent=2)}\n\n"
            "Implement this item only, in the repository above. Change only the files it names; list anything "
            "else that must change under remaining. Do not commit.",
            {"label": f"exec:{it['id']}", "phase": "Implement", "agent_type": "workflow-executor", "schema": EXEC_SCHEMA},
        )

    while pending:
        wave = [
            it
            for it in pending
            if all((d in done_ids or d not in ids) for d in (it.get("depends_on") or []))
        ]
        if not wave:
            log(
                f"dependency cycle among {', '.join(str(i['id']) for i in pending)}; "
                "running them one at a time in plan order"
            )
            wave = [pending[0]]
        for batch in batches_without_overlap(wave):
            results = await parallel(batch, exec_item)
            for idx, it in enumerate(batch):
                res = results[idx]
                item_results[it["id"]] = res
                if not res:
                    drop(f"work item {it['id']}", state["stop"] or "executor returned no result")
                elif res.get("status") != "done":
                    rem = "; ".join(res.get("remaining") or []) or "none listed"
                    log(f"item {it['id']}: {res.get('status')}; remaining: {rem}")
                done_ids.add(it["id"])
        pending = [it for it in pending if it["id"] not in done_ids]

    changed_files = unique(
        [
            rel_path(f, repo)
            for r in item_results.values()
            if r
            for f in (r.get("files_changed") or [])
        ]
    )

    # ---------------------------------------------------------------- Test
    tests: dict[str, Any] | None = None
    if plan_obj.get("tests_in_items") is True:
        tests = {"skipped": True, "reason": "the plan put the tests in its work items"}
        log("test-writer skipped: the plan put the tests in its work items")
    else:
        phase("Test")
        changed_str = ", ".join(changed_files) if changed_files else "(see git status)"
        tests = await spawn(
            f"{plan_block}\n\nFiles changed by the implementation: {changed_str}\n\n"
            "Write tests that cover the acceptance criteria and the changed code, following the project's test "
            "conventions, then run the whole suite and report the counts. Change test files only.",
            {"label": "tests", "phase": "Test", "agent_type": "workflow-test-writer", "schema": TEST_SCHEMA},
        )
        if not tests:
            drop("test writing", state["stop"] or "test-writer returned no result")

    # ---------------------------------------------------------------- Scope
    if paths:
        scope_paths = paths
    else:
        raw_scope_paths = [
            *(f for it in items for f in (it.get("files") or [])),
            *changed_files,
            *((tests.get("test_files") or []) if isinstance(tests, dict) else []),
        ]
        scope_paths = unique([rel_path(p, repo) for p in raw_scope_paths])

    phase("Scope")
    scope = await resolve_scope(spawn, scope_paths, repo, base, plugin_root)
    lenses = lenses_for(scope["risk"])
    log(f"{len(scope['files'])} files in scope, risk {scope['risk']}; lenses: {', '.join(l['key'] for l in lenses)}")

    # ---------------------------------------------------------------- Review / Verify / Fix
    def regions_from_fix(fix_obj: dict[str, Any], cur_scope: dict[str, Any]) -> dict[str, Any]:
        touched = unique([normalize_file(f, cur_scope["files"], repo) for f in (fix_obj.get("files_changed") or [])])
        regions: list[dict[str, Any]] = []
        for f_entry in fix_obj.get("fixes") or []:
            for reg in f_entry.get("regions") or []:
                regions.append(
                    {
                        "id": f_entry["id"],
                        "file": normalize_file(reg["file"], cur_scope["files"], repo),
                        "start_line": reg["start_line"],
                        "end_line": reg["end_line"],
                    }
                )
        some_without = any(not (f_entry.get("regions") or []) for f_entry in (fix_obj.get("fixes") or []))
        named = {r["file"] for r in regions}
        whole_files = touched if some_without else [t for t in touched if t not in named]
        return {
            "touched": touched,
            "regions": [r for r in regions if r["file"] not in whole_files],
            "whole_files": whole_files,
        }

    def follow_up_text(
        open_items: list[dict[str, Any]],
        refuted_items: list[dict[str, Any]],
        chg: dict[str, Any],
    ) -> str:
        brief_open = [
            {
                "id": f["id"],
                "severity": f.get("severity"),
                "title": f.get("title"),
                "file": f.get("file"),
                "line": f.get("line"),
                "failure_scenario": f.get("failure_scenario"),
            }
            for f in open_items
        ]
        brief_refuted = [{"title": f.get("title"), "file": f.get("file"), "line": f.get("line")} for f in refuted_items]
        whole_str = ", ".join(chg["whole_files"]) if chg["whole_files"] else "(none)"
        return (
            "\n\nThis is a follow-up round after fixes. Review only what the fixes changed:\n"
            f"- changed regions: {json.dumps(chg['regions'])}\n"
            f"- whole files (no exact regions were reported): {whole_str}\n\n"
            "Previously confirmed findings. Check each; if it is still present, report it again with previous_id set to its id:\n"
            f"{json.dumps(brief_open, indent=2)}\n\n"
            "Findings already refuted. Do not report them again unless the code at that location changed:\n"
            f"{json.dumps(brief_refuted, indent=2)}\n\n"
            "Report a new finding only if it lies inside the changed regions or whole files above."
        )

    open_findings: list[dict[str, Any]] = []
    refuted_all: list[dict[str, Any]] = []
    unverified_all: list[dict[str, Any]] = []
    notes_all: list[dict[str, Any]] = []
    lens_stats_all: list[dict[str, Any]] = []
    fix_log: list[dict[str, Any]] = []
    next_id = 1
    round_num = 0
    changed: dict[str, Any] | None = None

    while not state["stop"]:
        round_num += 1
        phase("Review")
        extra = follow_up_text(open_findings, refuted_all, changed) if changed else ""
        lens_out = await run_lenses(
            spawn,
            lenses,
            lambda l, ex=extra: lens_prompt(l, scope, scope["risk"], plan_obj.get("summary"), repo, base, ex),
            scope,
            round_num,
            repo,
        )
        findings = lens_out["findings"]
        missing = lens_out["missing"]
        open_ids = {f["id"] for f in open_findings}
        still_open = (
            open_findings
            if missing
            else [f for f in open_findings if any(n.get("previous_id") == f["id"] for n in findings)]
        )
        fresh = [f for f in findings if not (f.get("previous_id") and f.get("previous_id") in open_ids)]
        split = split_blocking(fresh)
        blocking = split["blocking"]
        notes = split["notes"]
        notes_all.extend({"round": round_num, **n} for n in notes)

        phase("Merge")
        candidates = await merge_duplicates(spawn, blocking, round_num)
        phase("Verify")
        ver_out = await verify_findings(spawn, candidates, scope, verifiers, round_num, repo, base)
        confirmed = ver_out["confirmed"]
        refuted = ver_out["refuted"]
        unverified = ver_out["unverified"]
        refuted_all.extend({"round": round_num, **f} for f in refuted)
        unverified_all.extend({"round": round_num, **f} for f in unverified)
        lens_stats_all.append({"round": round_num, "lenses": lens_stats(lenses, findings, confirmed)})

        new_confirmed: list[dict[str, Any]] = []
        for f in confirmed:
            new_confirmed.append({"id": f"ISSUE-{next_id}", "round": round_num, **f})
            next_id += 1
        open_findings = [*still_open, *new_confirmed]
        log(
            f"review round {round_num}: {len(open_findings)} open ({len(confirmed)} new, {len(still_open)} still open), "
            f"{len(refuted)} refuted, {len(unverified)} unverified, {len(notes)} notes"
        )

        if not open_findings or state["stop"]:
            break
        if round_num > max_fix_rounds:
            for f in open_findings:
                drop(f'{f["id"]} {f["severity"]} "{f["title"]}" ({f["file"]})', f"still open after {max_fix_rounds} fix rounds")
            break

        phase("Fix")
        fix = await spawn(
            f"{plan_block}\n\nFix these confirmed review findings (Fix Protocol: every id must come back FIXED "
            f"or DISPUTE with a justification):\n{json.dumps(open_findings, indent=2)}\n\n"
            "For every fix, report each region you changed (file, start_line, end_line). List every file you "
            "touched in files_changed. Do not commit.",
            {"label": f"fix:r{round_num}", "phase": "Fix", "agent_type": "workflow-executor", "schema": FIX_SCHEMA},
        )
        if not fix:
            drop(f"fix round {round_num}", state["stop"] or "executor returned no result")
            break
        fix_log.append({"round": round_num, "fixes": fix.get("fixes"), "files_changed": fix.get("files_changed")})
        for disputed in [x for x in (fix.get("fixes") or []) if x.get("status") == "DISPUTE"]:
            log(f"{disputed['id']} disputed: {disputed.get('detail')}")
        if not (fix.get("files_changed") or []):
            log(f"fix round {round_num} changed no files; the open findings go to sign-off without another review")
            for f in open_findings:
                drop(f'{f["id"]} {f["severity"]} "{f["title"]}" ({f["file"]})', "the fix round changed nothing")
            break

        changed = regions_from_fix(fix, scope)
        outside = [f for f in changed["touched"] if f not in scope["files"]]
        if outside:
            log(f"the fix touched files outside the scope ({', '.join(outside)}); resolving the scope again")
            phase("Scope")
            scope = await resolve_scope(spawn, unique([*scope_paths, *outside]), repo, base, plugin_root)
            lenses = lenses_for(scope["risk"])

    # ---------------------------------------------------------------- Browser check
    if not user_facing:
        browser_check: dict[str, Any] = {
            "required": False,
            "ran": False,
            "reason": "the plan does not mark the task as user-facing",
        }
    elif state["stop"]:
        browser_check = {
            "required": True,
            "ran": False,
            "status": "could_not_run",
            "reason": f"the run stopped early: {state['stop']}",
        }
    else:
        phase("Browser check")
        flows = plan_obj.get("user_flows") or "(none: derive them from the acceptance criteria)"
        changed_str = ", ".join(changed_files) if changed_files else "(see git status)"
        b_res = await spawn(
            f"{plan_block}\n\nUser-facing flows named by the plan: {flows}\n"
            f"Files changed: {changed_str}\n\n"
            "Check this change in a real browser against the running application: the golden path of the change, "
            "one adjacent path and one obvious failure case. Watch for console errors, page errors, 4xx and 5xx "
            "responses, unexpected redirects and missing elements. Delete any test records you create. Report what "
            "you verified and what you could not. If no browser tool is available or the application cannot be "
            "started, return status could_not_run with the reason. Change no project files.",
            {
                "label": "browser-check",
                "phase": "Browser check",
                "agent_type": "workflow-web-tester",
                "schema": BROWSER_SCHEMA,
            },
            True,
        )
        if b_res:
            browser_check = {"required": True, "ran": True, **b_res}
        else:
            reason = state["stop"] or "web-tester returned no result"
            browser_check = {"required": True, "ran": False, "status": "could_not_run", "reason": reason}
            drop("browser check", reason)

    browser_ok = (not browser_check["required"]) or (browser_check.get("status") == "passed")

    # ---------------------------------------------------------------- Sign-off
    if not sign_off_enabled:
        sign_off: dict[str, Any] = {"ran": False, "reason": "disabled with sign_off: false"}
    elif not browser_ok:
        if browser_check.get("status") == "failed":
            fails = "; ".join(f"{x['where']}: {x['detail']}" for x in (browser_check.get("failures") or []))
            reason = f"the browser check failed: {fails}"
        else:
            reason = f"the browser check could not run: {browser_check.get('reason')}"
        sign_off = {"ran": False, "reason": reason}
        drop("sign-off", reason)
    else:
        phase("Sign-off")
        browser_line = f"Browser check (JSON): {json.dumps(browser_check)}\n" if browser_check["required"] else ""
        stop_line = f"The run stopped early: {state['stop']}\n" if state["stop"] else ""
        s_res = await spawn(
            f"{plan_block}\n\nWork items (JSON): {json.dumps(items)}\n"
            f"Executor reports (JSON): {json.dumps(item_results)}\n"
            f"Test report (JSON): {json.dumps(tests)}\n"
            f"Files reviewed: {', '.join(scope['files'])}\n"
            f"Review findings still open: {json.dumps(open_findings)}\n"
            f"Blocking findings nobody could verify: {json.dumps(unverified_all)}\n"
            f"{browser_line}{stop_line}\n"
            "Verify every acceptance criterion against the code, run the build (if any) and the full test suite, "
            "and decide whether this work may be called complete. Base the verdict on the code, the suite and at "
            "most a few targeted checks of specific criteria; do not build new test inputs or run tracing tools. "
            "Keep your usual verdict format.",
            {
                "label": "sign-off",
                "phase": "Sign-off",
                "agent_type": "workflow-completion-guard",
                "schema": SIGNOFF_SCHEMA,
            },
            True,
        )
        sign_off = (
            {"ran": True, **s_res}
            if s_res
            else {"ran": False, "reason": state["stop"] or "completion-guard returned no result"}
        )
        if not s_res:
            drop("sign-off", sign_off["reason"])

    complete = (
        not state["stop"]
        and len(open_findings) == 0
        and len(unverified_all) == 0
        and ((not sign_off_enabled) or sign_off.get("approved") is True)
        and browser_ok
        and all(
            isinstance(item_results.get(it["id"]), dict) and item_results[it["id"]].get("status") == "done"
            for it in items
        )
    )

    # ---------------------------------------------------------------- Proof video
    if not user_facing:
        proof_video: dict[str, Any] = {"ran": False, "reason": "the task is not user-facing"}
    elif not browser_ok:
        proof_video = {"ran": False, "reason": "no passing browser check"}
    elif demo_skill is None:
        proof_video = {"ran": False, "skipped": True, "reason": 'disabled with demo_skill: "none"'}
    elif not complete:
        proof_video = {"ran": False, "reason": "the work is not complete"}
    else:
        phase("Proof video")
        skill_md_path = resolve_demo_skill_md(demo_skill, plugin_root)
        d_res = await spawn(
            f"{plan_block}\n\nPlugin root: {plugin_root}\n"
            f"Browser check that passed (JSON): {json.dumps(browser_check)}\n\n"
            f'Record a demo of this change with the skill named "{demo_skill}": read its instructions at '
            f"`{skill_md_path}` with `read_file` and follow them. "
            "Show the golden path of the change. Report where the recording was saved. Change no project files. "
            'If the skill\'s dependency check reports missing dependencies, install nothing: return status "skipped" '
            "and list them in missing. Save the recording outside the repository.",
            {
                "label": "proof-video",
                "phase": "Proof video",
                "agent_type": "workflow-web-tester",
                "schema": DEMO_SCHEMA,
            },
            True,
        )
        if d_res and d_res.get("status") == "skipped":
            missing_deps = d_res.get("missing") if isinstance(d_res.get("missing"), list) else []
            proof_video = {
                "ran": False,
                "skipped": True,
                "skill": demo_skill,
                "missing": missing_deps,
                "reason": "recorder dependencies missing: " + (", ".join(missing_deps) or str(d_res.get("notes") or "")),
                "notes": d_res.get("notes"),
            }
        elif d_res:
            proof_video = {"ran": True, "skill": demo_skill, **d_res}
        else:
            proof_video = {"ran": False, "reason": state["stop"] or "web-tester returned no result"}
            drop("proof video", proof_video["reason"])

    return {
        "status": "complete" if complete else "needs_attention",
        "stopped": state["stop"],
        "agents_used": state["used"],
        "items": [
            {"id": it["id"], "title": it["title"], **(item_results.get(it["id"]) or {"status": "no_result"})}
            for it in items
        ],
        "skipped_optional": [{"id": it["id"], "title": it["title"]} for it in skipped_optional],
        "changed_files": changed_files,
        "scope": scope,
        "lenses": [l["key"] for l in lenses],
        "effort": effort_record(efforts),
        "tiers": models,
        "judge_fallback": fallback_record(fallback, state),
        "tests": tests,
        "review": {
            "rounds": round_num,
            "open": open_findings,
            "fixes": fix_log,
            "refuted": refuted_all,
            "unverified": unverified_all,
            "notes": notes_all,
            "lens_stats": lens_stats_all,
        },
        "sign_off": sign_off,
        "user_facing": user_facing,
        "browser_check": browser_check,
        "proof_video": proof_video,
        "dropped": dropped,
    }


print(json.dumps(await run_implement(args), indent=2))
