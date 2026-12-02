"""Antigravity dynamic workflow: plan (explore in parallel, then architect returns plan or questions)."""

import json
import re
from pathlib import Path
from typing import Any

META: dict[str, Any] = {
    "name": "plan",
    "description": "Explore the codebase in parallel, then a judge returns a complete plan or the open questions that block one",
    "phases": [
        {"title": "Explore", "detail": "parallel read-only explorers, one per angle"},
        {"title": "Judge", "detail": "architect decides: complete plan or open questions"},
    ],
}

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
MODEL_TIERS = ("inherit", "pro", "flash", "flash_lite")
DEFAULT_JUDGE_MODEL = "inherit"
DEFAULT_WORKER_MODEL = "flash"
DEFAULT_JUDGE_FALLBACK = "pro"

DEFAULT_ANGLES = [
    "Code paths: the modules, functions and call sites this task would change or extend",
    "Conventions: the nearest existing analog to what is being built, naming, error handling, and how tests are laid out",
    "Constraints: docs, READMEs, specs, configuration and dependency versions that limit how this can be built",
]

FINDINGS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["angle", "findings", "relevant_files"],
    "properties": {
        "angle": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["claim", "files"],
                "properties": {
                    "claim": {"type": "string"},
                    "files": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "relevant_files": {"type": "array", "items": {"type": "string"}},
        "conventions": {"type": "array", "items": {"type": "string"}},
        "unknowns": {"type": "array", "items": {"type": "string"}, "description": "What the code could not answer"},
    },
}

JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["status"],
    "properties": {
        "status": {"type": "string", "enum": ["plan", "questions"]},
        "explore": {
            "type": "array",
            "items": {"type": "string"},
            "description": "With questions only: areas the findings do not cover and the next round must explore",
        },
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["question", "why"],
                "properties": {
                    "question": {"type": "string"},
                    "why": {"type": "string", "description": "How the answer changes the plan"},
                    "options": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "plan": {
            "type": "object",
            "required": ["summary", "acceptance_criteria", "work_items"],
            "properties": {
                "summary": {"type": "string"},
                "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
                "work_items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["id", "title", "description", "files"],
                        "properties": {
                            "id": {"type": "string"},
                            "title": {"type": "string"},
                            "description": {
                                "type": "string",
                                "description": "Enough detail for an executor to work without re-deriving the design",
                            },
                            "files": {"type": "array", "items": {"type": "string"}},
                            "analog": {"type": "string", "description": "Existing file to match"},
                            "depends_on": {"type": "array", "items": {"type": "string"}},
                            "optional": {
                                "type": "boolean",
                                "description": "true for hardening or policy beyond the acceptance criteria",
                            },
                        },
                    },
                },
                "tests_in_items": {
                    "type": "boolean",
                    "description": "true when the work items themselves write the tests that cover the acceptance criteria",
                },
                "user_facing": {
                    "type": "boolean",
                    "description": "true when the repository is a web project, or the change touches user-facing views, routes, forms, redirects or auth gates; implement then checks the change in a browser before sign-off",
                },
                "user_flows": {
                    "type": "string",
                    "description": "With user_facing: how to start the application when the findings say, and the golden path, one adjacent path and one obvious failure case to check in the browser",
                },
                "risks": {"type": "array", "items": {"type": "string"}},
                "testing": {"type": "string"},
                "assumptions": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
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


def check_effort(name: str, value: Any) -> str | None:
    if value is None or value == "":
        return None
    if value not in EFFORT_LEVELS:
        raise ValueError(f"{name} must be one of {', '.join(EFFORT_LEVELS)} (got {json.dumps(value)})")
    return str(value)


def check_model_tier(name: str, value: Any) -> str | None:
    if value is None or value == "":
        return None
    if value not in MODEL_TIERS:
        raise ValueError(f"{name} must be one of {', '.join(MODEL_TIERS)} (got {json.dumps(value)})")
    return str(value)


def check_fallback(name: str, value: Any, judge_model: str) -> str | None:
    if value is None or value == "":
        return "inherit" if judge_model == "pro" else DEFAULT_JUDGE_FALLBACK
    if value == "none":
        return None
    if not isinstance(value, str) or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._:/@\[\]-]*$", value):
        raise ValueError(f'{name} must be a model tier or alias, or "none" (got {json.dumps(value)})')
    return value


async def run_plan(raw_args: Any) -> dict[str, Any]:
    inp = args_object(raw_args, "task") or {}
    task = inp.get("task")
    if not task or not isinstance(task, str):
        raise ValueError("plan: a task is required: pass it as args.task, or as the text after /plan")

    repo = str(inp.get("repo") or ".")
    round_num = int(inp.get("round") or 1)
    answers = inp.get("answers") or []
    prior_findings = inp["findings"] if isinstance(inp.get("findings"), list) else []
    explore = [x for x in (inp.get("explore") or []) if x] if isinstance(inp.get("explore"), list) else []

    judge_effort = check_effort("plan: judge_effort", inp.get("judge_effort"))
    worker_effort = check_effort("plan: worker_effort", inp.get("worker_effort"))
    effort_rec = {"judge": judge_effort or "frontmatter", "worker": worker_effort or "frontmatter"}

    judge_explicit = check_model_tier("plan: judge_model", inp.get("judge_model"))
    worker_explicit = check_model_tier("plan: worker_model", inp.get("worker_model"))
    judge_model = judge_explicit or ("flash" if judge_effort == "low" else DEFAULT_JUDGE_MODEL)
    if worker_explicit:
        worker_model = worker_explicit
    elif worker_effort == "low":
        worker_model = "flash_lite"
    elif worker_effort in ("high", "xhigh", "max") or judge_effort in ("xhigh", "max"):
        worker_model = "pro"
    else:
        worker_model = DEFAULT_WORKER_MODEL

    tiers_rec = {"judge": judge_model, "worker": worker_model}
    fallback = check_fallback("plan: judge_fallback", inp.get("judge_fallback"), judge_model)
    fallbacks_used: list[dict[str, Any]] = []

    raw_angles = inp.get("angles")
    if prior_findings:
        angles = explore
    elif isinstance(raw_angles, list) and len(raw_angles) > 0:
        angles = [str(a) for a in raw_angles if a]
    else:
        angles = list(DEFAULT_ANGLES)

    answers_block = ""
    if answers:
        lines = [f"{i + 1}. Q: {a['question']}\n   A: {a['answer']}" for i, a in enumerate(answers)]
        answers_block = "\n\nAnswers from earlier rounds (treat as requirements):\n" + "\n".join(lines)

    phase("Explore")
    if prior_findings:
        area_msg = f"exploring {len(angles)} new areas" if angles else "no new exploration"
        log(f"follow-up round: reusing {len(prior_findings)} earlier findings; {area_msg}")

    indexed_angles = list(enumerate(angles))

    async def explore_one(item: tuple[int, str]) -> dict[str, Any] | None:
        idx, angle = item
        prompt = (
            f"Repository: {repo}\nTask being planned: {task}{answers_block}\n\n"
            f"Your angle: {angle}\n\n"
            "Explore read-only from this angle and report what a planner needs: concrete claims with the files "
            "that support them, the files that matter, the conventions to follow, and what the code cannot answer."
        )
        try:
            return await agent(
                prompt,
                schema=FINDINGS_SCHEMA,
                role=f"explore:r{round_num}.{idx + 1}",
                type_name="workflow-explorer",
                model=worker_model,
            )
        except Exception:
            return None

    raw_fresh = await parallel(indexed_angles, explore_one) if indexed_angles else []
    fresh = [r for r in raw_fresh if r]
    if len(fresh) < len(angles):
        log(f"{len(angles) - len(fresh)} of {len(angles)} explorers returned nothing; the judge works from the rest")
    explored = [*prior_findings, *fresh]

    phase("Judge")
    judge_label = f"judge:r{round_num}"
    judge_prompt = (
        f"Repository: {repo}\nTask: {task}{answers_block}\n\n"
        f"Exploration findings (JSON):\n{json.dumps(explored, indent=2)}\n\n"
        "Work from these findings; do not explore the codebase again. Open a file only to confirm a specific "
        "detail the findings leave ambiguous. If an area the plan depends on is not covered, return status "
        '"questions" and name it under explore, so the next round explores just that.\n\n'
        "Decide whether a complete plan can be written without guessing. If a requirement, constraint or "
        'acceptance criterion is missing and its answer would change the design, return status "questions" '
        'with only those questions. Otherwise return status "plan": numbered testable acceptance criteria, '
        "and work items an executor can follow, each naming its files, the analog to match, and the ids it "
        "depends on. Items that share a file must depend on each other. Executors see only the plan and "
        "their own work item, never this task text: copy any exact text, values or code the task gives into "
        "the work item that needs it, verbatim.\n\n"
        "Write the smallest plan that meets the acceptance criteria. Hardening, extra validation or policy "
        "beyond them goes into separate work items marked optional: true, not into the required items. Set "
        "tests_in_items to true when the work items themselves write the tests that cover the acceptance "
        "criteria. Set user_facing to true when the repository is a web project, or the change touches "
        "user-facing views, routes, forms, redirects or auth gates, and describe in user_flows the golden "
        "path, one adjacent path and one obvious failure case to check in a browser; implement then runs a "
        "browser check before sign-off. Do not write the plan to disk; return it."
    )

    verdict: dict[str, Any] | None = None
    try:
        verdict = await agent(
            judge_prompt,
            schema=JUDGE_SCHEMA,
            role=judge_label,
            type_name="workflow-architect",
            model=judge_model,
        )
    except Exception:
        if not fallback:
            raise
        verdict = None

    if verdict is None and fallback:
        log(
            f"{judge_label} returned no result. A workflow cannot see why; an unavailable model is one cause. "
            f"Retrying once on {fallback}."
        )
        try:
            verdict = await agent(
                judge_prompt,
                schema=JUDGE_SCHEMA,
                role=f"{judge_label}:fallback",
                type_name="workflow-architect",
                model=fallback,
            )
        except Exception:
            verdict = None
        fallbacks_used.append(
            {"label": judge_label, "model": fallback, "result": "no result" if verdict is None else "ok"}
        )

    fallback_rec = {"model": fallback or "none", "used": fallbacks_used}
    if not verdict:
        raise RuntimeError("plan: the judge returned no result")

    if verdict.get("status") == "plan" and not verdict.get("plan"):
        log('judge said "plan" but returned none; reporting as questions')
        return {
            "status": "questions",
            "round": round_num,
            "findings": explored,
            "explore": [],
            "effort": effort_rec,
            "tiers": tiers_rec,
            "judge_fallback": fallback_rec,
            "questions": [
                {"question": "The judge returned no plan; rerun or narrow the task.", "why": "No plan was produced"}
            ],
        }

    if verdict.get("status") == "plan":
        plan_obj = verdict["plan"]
        optional = [w for w in (plan_obj.get("work_items") or []) if w.get("optional") is True]
        if optional:
            log(f"{len(optional)} optional work items; implement skips them unless args.include_optional is true")
        return {
            "status": "plan",
            "round": round_num,
            "task": task,
            "plan": plan_obj,
            "effort": effort_rec,
            "tiers": tiers_rec,
            "judge_fallback": fallback_rec,
        }

    return {
        "status": "questions",
        "round": round_num,
        "questions": verdict.get("questions") or [],
        "explore": verdict.get("explore") or [],
        "findings": explored,
        "effort": effort_rec,
        "tiers": tiers_rec,
        "judge_fallback": fallback_rec,
    }


print(json.dumps(await run_plan(args), indent=2))
