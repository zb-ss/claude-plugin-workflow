#!/usr/bin/env python3
"""Behavioural and structural tests for Antigravity Python workflow scripts.

Executes antigravity/skills/{plan,review,implement}/workflow.py against an in-memory
stub of Antigravity's `run_workflow` runtime (`agent`, `parallel`, `pipeline`,
`phase`, `log`, `args`) so every control-flow path runs without spawning real LLMs.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import io
import json
import unittest
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "antigravity" / "skills"


def extract_review_core(rel_path: str) -> str:
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    start_marker = "# ==== shared review core: keep identical in review.py and implement.py ===="
    end_marker = "# ==== end shared review core ===="
    assert start_marker in text and end_marker in text, f"{rel_path} missing shared review core markers"
    start = text.index(start_marker)
    end = text.index(end_marker) + len(end_marker)
    return text[start:end]


async def run_workflow_script(
    skill_name: str,
    wf_args: Any,
    responder: Callable[[dict[str, Any]], Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str], list[str]]:
    script_path = SKILLS_DIR / skill_name / "workflow.py"
    source = script_path.read_text(encoding="utf-8")
    code = compile(source, str(script_path), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)

    calls: list[dict[str, Any]] = []
    logs: list[str] = []
    phases: list[str] = []

    async def stub_agent(
        prompt: str | None = None,
        schema: dict[str, Any] | None = None,
        role: str | None = None,
        type_name: str = "self",
        workspace: str = "inherit",
        model: str | None = None,
    ) -> Any:
        kind = type_name.removeprefix("workflow-")
        call = {
            "prompt": prompt or "",
            "schema": schema,
            "role": role or "",
            "type_name": type_name,
            "kind": kind,
            "workspace": workspace,
            "model": model,
        }
        calls.append(call)
        res = responder(call)
        if asyncio.iscoroutine(res):
            return await res
        return res

    async def stub_parallel(items: list[Any], fn: Callable[[Any], Any]) -> list[Any]:
        # Real Antigravity parallel cancels siblings if `fn(item)` raises unhandled!
        return list(await asyncio.gather(*(fn(item) for item in items)))

    async def stub_pipeline(items: list[Any], fn: Callable[[Any], Any]) -> list[Any]:
        out: list[Any] = []
        for item in items:
            out.append(await fn(item))
        return out

    stdout_buf = io.StringIO()
    env: dict[str, Any] = {
        "__builtins__": __builtins__,
        "args": wf_args,
        "agent": stub_agent,
        "parallel": stub_parallel,
        "pipeline": stub_pipeline,
        "phase": lambda name: phases.append(str(name)),
        "log": lambda *parts: logs.append(" ".join(str(p) for p in parts)),
        "WORKSPACES": (str(ROOT),),
        "CONVERSATION_ID": "test-conv",
        "STEP_INDEX": 1,
    }

    with contextlib.redirect_stdout(stdout_buf):
        coro = eval(code, env)  # noqa: S307 - executing compiled test target with top-level await
        if asyncio.iscoroutine(coro):
            await coro

    parsed = json.loads(stdout_buf.getvalue())
    return parsed, calls, logs, phases


def make_finding(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "severity": "MAJOR",
        "confidence": "high",
        "title": "Off-by-one in loop",
        "file": "src/a.py",
        "line": 10,
        "failure_scenario": "Empty input accesses index 0 and raises IndexError",
        "fix": "Guard empty list before indexing",
    }
    base.update(overrides)
    return base


def verdicts_for(
    prompt: str,
    real_fn: Callable[[dict[str, Any]], bool] = lambda _f: True,
    with_evidence: bool = True,
) -> dict[str, Any]:
    chunk = json.loads(prompt[prompt.rfind("\n\n[") + 2 :])
    verdicts: list[dict[str, Any]] = []
    for item in chunk:
        ev = (
            {"file": item["file"], "line": item.get("line") or 1, "quote": "return items[0]"}
            if with_evidence
            else {"file": "", "line": 0, "quote": ""}
        )
        verdicts.append(
            {
                "index": item["index"],
                "real": real_fn(item),
                "reason": "checked against file",
                "evidence": ev,
            }
        )
    return {"verdicts": verdicts}


class AgyWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def test_shared_review_core_identical_and_phases_declared(self) -> None:
        self.assertEqual(
            extract_review_core("antigravity/skills/review/workflow.py"),
            extract_review_core("antigravity/skills/implement/workflow.py"),
        )
        for skill in ("plan", "review", "implement"):
            path = SKILLS_DIR / skill / "workflow.py"
            tree = ast.parse(path.read_text(encoding="utf-8"))
            meta_phases: set[str] | None = None
            called_phases: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "META":
                    meta_val = ast.literal_eval(node.value)  # type: ignore[arg-type]
                    meta_phases = {p["title"] for p in meta_val["phases"]}
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "phase":
                    if node.args and isinstance(node.args[0], ast.Constant):
                        called_phases.add(str(node.args[0].value))
            self.assertIsNotNone(meta_phases, f"{skill} missing literal META")
            self.assertEqual(called_phases, meta_phases, f"{skill} phase calls must match META['phases']")

    async def test_plan_questions_followup_and_judge_exception_fallback(self) -> None:
        attempts = {"judge": 0}

        def responder(call: dict[str, Any]) -> Any:
            if call["kind"] == "explorer":
                self.assertEqual(call["model"], "flash")
                return {
                    "angle": "code",
                    "findings": [{"claim": "Uses FastAPI", "files": ["src/app.py"]}],
                    "relevant_files": ["src/app.py"],
                }
            if call["kind"] == "architect":
                attempts["judge"] += 1
                if attempts["judge"] == 1:
                    self.assertEqual(call["model"], "inherit")
                    raise RuntimeError("RESOURCE_EXHAUSTED: 429 quota")
                self.assertEqual(call["model"], "pro")
                return {
                    "status": "questions",
                    "explore": ["Auth middleware"],
                    "questions": [{"question": "Per-IP or per-user?", "why": "Changes key design"}],
                }
            raise AssertionError(f"unexpected call {call}")

        res1, calls1, _logs1, phases1 = await run_workflow_script(
            "plan",
            {"task": "Add rate limiting", "repo": "/tmp/repo"},
            responder,
        )
        self.assertEqual(res1["status"], "questions")
        self.assertEqual(len([c for c in calls1 if c["kind"] == "explorer"]), 3)
        self.assertEqual(res1["judge_fallback"]["used"], [{"label": "judge:r1", "model": "pro", "result": "ok"}])
        self.assertEqual(phases1, ["Explore", "Judge"])

        # Round 2 reuses findings and explores only `explore`, upgrading worker to `pro` on careful effort.
        def responder_r2(call: dict[str, Any]) -> Any:
            if call["kind"] == "explorer":
                self.assertEqual(call["model"], "pro")
                return {"angle": "Auth middleware", "findings": [], "relevant_files": ["src/auth.py"]}
            return {
                "status": "plan",
                "plan": {
                    "summary": "Per-IP limiter",
                    "acceptance_criteria": ["Blocks 6th attempt"],
                    "work_items": [
                        {"id": "W1", "title": "Add limiter", "description": "Implement", "files": ["src/auth.py"]},
                        {
                            "id": "W2",
                            "title": "Metrics",
                            "description": "Extra",
                            "files": ["src/metrics.py"],
                            "optional": True,
                        },
                    ],
                },
            }

        res2, calls2, _logs2, _phases2 = await run_workflow_script(
            "plan",
            {
                "task": "Add rate limiting",
                "answers": [{"question": "Per-IP or per-user?", "answer": "Per-IP"}],
                "findings": res1["findings"],
                "explore": res1["explore"],
                "round": 2,
                "judge_effort": "xhigh",
            },
            responder_r2,
        )
        self.assertEqual(res2["status"], "plan")
        self.assertEqual(len([c for c in calls2 if c["kind"] == "explorer"]), 1)
        self.assertEqual(res2["tiers"], {"judge": "inherit", "worker": "pro"})

    async def test_review_merge_bool_guard_and_majority_verification(self) -> None:
        v_counter = {"n": 0}

        def responder(call: dict[str, Any]) -> Any:
            if call["kind"] == "scope":
                self.assertEqual(call["model"], "flash_lite")
                self.assertIn("Plugin root: /opt/wf-plugin", call["prompt"])
                return {"risk": "high", "files": ["src/a.py"], "untracked": []}
            if call["kind"] == "reviewer-deep":
                return {
                    "findings": [
                        make_finding(severity="CRITICAL", title="[ISSUE-1] SQL injection"),
                        make_finding(severity="MINOR", title="Rename temp var"),
                    ]
                }
            if call["kind"] == "security-deep":
                return {"findings": [make_finding(severity="MAJOR", title="Same SQL injection")]}
            if call["kind"] == "finding-merger":
                # First test valid merge [[0, 1]]
                return {"groups": [[0, 1]]}
            if call["kind"] == "verifier":
                v_counter["n"] += 1
                # 2 real, 1 not real -> majority confirmed (2 of 3)
                is_real = v_counter["n"] <= 2
                return verdicts_for(call["prompt"], real_fn=lambda _f, r=is_real: r)
            raise AssertionError(f"unexpected {call}")

        res, calls, _logs, _phases = await run_workflow_script(
            "review",
            {"repo": "/tmp/repo", "plugin_root": "/opt/wf-plugin"},
            responder,
        )
        self.assertEqual(res["status"], "done")
        self.assertEqual(len(res["confirmed"]), 1)
        self.assertEqual(res["confirmed"][0]["id"], "ISSUE-1")
        self.assertEqual(res["confirmed"][0]["severity"], "CRITICAL")
        self.assertEqual(res["confirmed"][0]["lens"], "quality+security")
        self.assertEqual(res["confirmed"][0]["votes"], "2 real, 1 not real, 0 without evidence (of 3)")
        self.assertEqual(len(res["notes"]), 1)
        self.assertEqual(len([c for c in calls if c["kind"] == "verifier"]), 3)

        # Also verify Python bool `[True]` is rejected by `is_partition`!
        def bool_merge_responder(call: dict[str, Any]) -> Any:
            if call["kind"] == "scope":
                return {"risk": "high", "files": ["src/a.py"], "untracked": []}
            if call["kind"] in ("reviewer-deep", "security-deep"):
                return {"findings": [make_finding(severity="MAJOR")]}
            if call["kind"] == "finding-merger":
                return {"groups": [[0, True]]}
            if call["kind"] == "verifier":
                return verdicts_for(call["prompt"], with_evidence=False)
            raise AssertionError(call["kind"])

        res_bool, _calls_b, logs_b, _ph = await run_workflow_script("review", {}, bool_merge_responder)
        self.assertTrue(any("not an exact partition" in line for line in logs_b))
        self.assertEqual(len(res_bool["unverified"]), 2)

    async def test_implement_batches_fix_loop_browser_signoff_and_demo(self) -> None:
        plan_input = {
            "task": "Add login banner",
            "plan": {
                "summary": "Show banner on login",
                "acceptance_criteria": ["Banner renders"],
                "user_facing": True,
                "user_flows": "Open /login and verify banner",
                "work_items": [
                    {"id": "W1", "title": "Banner view", "description": "View", "files": ["src/view.py"]},
                    {"id": "W2", "title": "Same file tweak", "description": "Tweak", "files": ["src/view.py"]},
                    {"id": "W3", "title": "Optional polish", "description": "Opt", "files": ["src/opt.py"], "optional": True},
                ],
            },
        }
        review_round = {"r": 0}
        active_exec = {"cur": 0, "max_concurrent": 0}

        async def responder(call: dict[str, Any]) -> Any:
            kind = call["kind"]
            if kind == "executor" and call["role"].startswith("exec:"):
                active_exec["cur"] += 1
                active_exec["max_concurrent"] = max(active_exec["max_concurrent"], active_exec["cur"])
                await asyncio.sleep(0.01)
                active_exec["cur"] -= 1
                return {"status": "done", "files_changed": ["src/view.py"], "notes": "implemented"}
            if kind == "test-writer":
                return {"test_files": ["tests/test_view.py"], "passed": 5, "failed": 0}
            if kind == "scope":
                return {"risk": "low", "files": ["src/view.py", "tests/test_view.py"], "untracked": []}
            if kind == "reviewer-deep":
                review_round["r"] += 1
                if review_round["r"] == 1:
                    return {"findings": [make_finding(file="src/view.py", title="Unescaped banner text")]}
                return {"findings": []}
            if kind == "verifier":
                return verdicts_for(call["prompt"])
            if kind == "executor" and call["role"].startswith("fix:"):
                return {
                    "fixes": [
                        {
                            "id": "ISSUE-1",
                            "status": "FIXED",
                            "detail": "Escaped HTML",
                            "regions": [{"file": "src/view.py", "start_line": 8, "end_line": 12}],
                        }
                    ],
                    "files_changed": ["src/view.py"],
                }
            if kind == "web-tester" and call["role"] == "browser-check":
                return {"status": "passed", "verified": ["golden path"], "not_verified": []}
            if kind == "completion-guard":
                return {"approved": True, "issues": []}
            if kind == "web-tester" and call["role"] == "proof-video":
                self.assertIn("skills/record-demo/SKILL.md", call["prompt"])
                return {"status": "skipped", "notes": "no ffmpeg", "missing": ["ffmpeg"]}
            raise AssertionError(f"unexpected call {call}")

        res, _calls, _logs, _phases = await run_workflow_script(
            "implement",
            {"plan": plan_input, "repo": str(ROOT), "plugin_root": str(ROOT / "antigravity")},
            responder,
        )
        # W1 and W2 share src/view.py so they must never execute concurrently.
        self.assertEqual(active_exec["max_concurrent"], 1)
        self.assertEqual([i["id"] for i in res["skipped_optional"]], ["W3"])
        self.assertEqual(res["review"]["rounds"], 2)
        self.assertEqual(res["review"]["open"], [])
        self.assertEqual(res["status"], "complete")
        self.assertTrue(res["browser_check"]["ran"])
        self.assertTrue(res["sign_off"]["approved"])
        self.assertEqual(res["proof_video"]["skipped"], True)
        self.assertEqual(res["proof_video"]["missing"], ["ffmpeg"])


if __name__ == "__main__":
    unittest.main()
