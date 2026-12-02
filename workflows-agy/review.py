"""Antigravity dynamic workflow: review (scope -> lenses -> merge -> evidence-backed verifiers)."""

import json
import os
import re
from pathlib import Path
from typing import Any

META: dict[str, Any] = {
    "name": "review",
    "description": "Scoped review of a change: blocking findings are merged, checked by evidence-quoting verifiers and returned; minor ones come back as notes",
    "phases": [
        {"title": "Scope", "detail": "resolve the files in scope and classify the change risk"},
        {"title": "Review", "detail": "quality lens, plus the security lens unless the risk is low"},
        {"title": "Merge", "detail": "group duplicate findings across lenses"},
        {"title": "Verify", "detail": "verifiers quote the line each verdict rests on"},
    ],
}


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


# {{SHARED_REVIEW_CORE}}


async def run_review(raw_args: Any) -> dict[str, Any]:
    inp = args_object(raw_args, "context") or {}
    repo = str(inp.get("repo") or ".")
    base = str(inp.get("base") or "HEAD")
    raw_paths = inp.get("paths")
    paths = [str(p) for p in raw_paths if p] if isinstance(raw_paths, list) else []
    verifiers = max(1, int(inp.get("verifiers") or 3))
    max_agents = max(1, int(inp.get("max_agents") or 25))
    plugin_root = resolve_plugin_root(inp, repo)

    efforts = {
        "judge": check_effort("review: judge_effort", inp.get("judge_effort")),
        "worker": check_effort("review: worker_effort", inp.get("worker_effort")),
    }
    models = resolve_models("review", inp, efforts)
    fallback = check_fallback("review: judge_fallback", inp.get("judge_fallback"), models["judge"])
    spawn, state = make_spawner(max_agents, 0, models, fallback)

    phase("Scope")
    scope = await resolve_scope(spawn, paths, repo, base, plugin_root)
    if not scope["files"]:
        why = (
            f"scope could not be resolved: {scope['error']}"
            if scope.get("error")
            else "no uncommitted change matches the given paths"
        )
        log(f"nothing reviewed: {why}")
        return {
            "status": "scope_failed" if scope.get("error") else "empty",
            "base": base,
            "paths": paths,
            "scope": scope,
            "confirmed": [],
            "refuted": [],
            "unverified": [],
            "notes": [],
            "effort": effort_record(efforts),
            "tiers": models,
            "judge_fallback": fallback_record(fallback, state),
            "agents_used": state["used"],
            "stopped": state["stop"],
            "summary": f"nothing reviewed: {why}",
        }

    lenses = lenses_for(scope["risk"])
    log(f"{len(scope['files'])} files in scope, risk {scope['risk']}; lenses: {', '.join(l['key'] for l in lenses)}")

    phase("Review")
    lens_out = await run_lenses(
        spawn,
        lenses,
        lambda l: lens_prompt(l, scope, scope["risk"], inp.get("context"), repo, base),
        scope,
        1,
        repo,
    )
    findings = lens_out["findings"]
    missing = lens_out["missing"]
    split = split_blocking(findings)
    blocking = split["blocking"]
    notes = split["notes"]
    log(f"{len(findings)} findings: {len(blocking)} blocking, {len(notes)} notes")

    phase("Merge")
    candidates = await merge_duplicates(spawn, blocking, 1)

    phase("Verify")
    ver_out = await verify_findings(spawn, candidates, scope, verifiers, 1, repo, base)
    confirmed = ver_out["confirmed"]
    refuted = ver_out["refuted"]
    unverified = ver_out["unverified"]
    numbered = [{"id": f"ISSUE-{i + 1}", **f} for i, f in enumerate(confirmed)]

    crit_count = sum(1 for c in numbered if c.get("severity") == "CRITICAL")
    maj_count = sum(1 for c in numbered if c.get("severity") == "MAJOR")

    return {
        "status": "stopped" if state["stop"] else "done",
        "base": base,
        "paths": paths,
        "scope": scope,
        "lenses_run": [l["key"] for l in lenses],
        "lenses_missing": missing,
        "lens_stats": lens_stats(lenses, findings, confirmed),
        "confirmed": numbered,
        "refuted": refuted,
        "unverified": unverified,
        "notes": notes,
        "effort": effort_record(efforts),
        "tiers": models,
        "judge_fallback": fallback_record(fallback, state),
        "agents_used": state["used"],
        "stopped": state["stop"],
        "summary": (
            f"{len(numbered)} confirmed ({crit_count} CRITICAL, {maj_count} MAJOR), "
            f"{len(refuted)} refuted, {len(unverified)} unverified, {len(notes)} notes; risk {scope['risk']}"
        ),
    }


print(json.dumps(await run_review(args), indent=2))
