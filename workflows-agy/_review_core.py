BLOCKING = {"CRITICAL", "MAJOR"}
RANK = {"CRITICAL": 3, "MAJOR": 2, "MINOR": 1}
VERIFY_BATCH = 4

FINDINGS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["findings"],
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["severity", "confidence", "title", "file", "failure_scenario", "fix"],
                "properties": {
                    "severity": {"type": "string", "enum": ["CRITICAL", "MAJOR", "MINOR"]},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                    "title": {"type": "string"},
                    "file": {"type": "string", "description": "Path relative to the repository root"},
                    "line": {"type": "integer"},
                    "failure_scenario": {
                        "type": "string",
                        "description": "The input or state, and the wrong result it produces",
                    },
                    "evidence": {"type": "string"},
                    "fix": {"type": "string"},
                    "previous_id": {
                        "type": "string",
                        "description": "Only when re-reporting a finding from an earlier round: its id",
                    },
                },
            },
        },
    },
}

VERDICTS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["verdicts"],
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["index", "real", "reason", "evidence"],
                "properties": {
                    "index": {"type": "integer"},
                    "real": {
                        "type": "boolean",
                        "description": "true only if the defect exists and its failure scenario can happen",
                    },
                    "reason": {"type": "string"},
                    "evidence": {
                        "type": "object",
                        "required": ["file", "line", "quote"],
                        "properties": {
                            "file": {"type": "string"},
                            "line": {"type": "integer"},
                            "quote": {
                                "type": "string",
                                "description": "The exact text of that line, copied from the file",
                            },
                        },
                    },
                },
            },
        },
    },
}

MERGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["groups"],
    "properties": {
        "groups": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
    },
}

SCOPE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["risk", "files"],
    "properties": {
        "risk": {"type": "string", "enum": ["low", "medium", "high"]},
        "signals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"category": {"type": "string"}, "where": {"type": "string"}},
            },
        },
        "files": {"type": "array", "items": {"type": "string"}},
        "untracked": {"type": "array", "items": {"type": "string"}},
        "lines_changed": {"type": "integer"},
        "error": {"type": "string"},
    },
}

QUALITY_LENS = {"key": "quality", "agent_type": "workflow-reviewer-deep"}
SECURITY_LENS = {"key": "security", "agent_type": "workflow-security-deep"}
SECURITY_CHECKLIST = (
    "\n\nThe change was classified low risk, so no separate security review runs. Also check briefly for: "
    "untrusted input reaching a shell, SQL, file path or HTML sink; secrets or credentials in code, logs "
    "or errors; new network calls or file writes outside the repository; weakened authentication or "
    "permission checks. Report what you find as normal findings."
)

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
MODEL_TIERS = ("inherit", "pro", "flash", "flash_lite")
DEFAULT_JUDGE_MODEL = "inherit"
DEFAULT_WORKER_MODEL = "flash"
DEFAULT_MECHANICAL_MODEL = "flash_lite"
DEFAULT_JUDGE_FALLBACK = "pro"

JUDGE_TYPES = {
    "workflow-architect",
    "workflow-reviewer-deep",
    "workflow-security-deep",
    "workflow-completion-guard",
}
WORKER_TYPES = {
    "workflow-explorer",
    "workflow-executor",
    "workflow-test-writer",
    "workflow-verifier",
    "workflow-web-tester",
}


def is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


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


def check_fallback(name: str, value: Any, judge_model: str = DEFAULT_JUDGE_MODEL) -> str | None:
    if value is None or value == "":
        return "inherit" if judge_model == "pro" else DEFAULT_JUDGE_FALLBACK
    if value == "none":
        return None
    if not isinstance(value, str) or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._:/@\[\]-]*$", value):
        raise ValueError(f'{name} must be a model tier or alias, or "none" (got {json.dumps(value)})')
    return value


def resolve_models(
    prefix: str,
    raw_input: dict[str, Any],
    efforts: dict[str, str | None],
) -> dict[str, str]:
    judge_explicit = check_model_tier(f"{prefix}: judge_model", raw_input.get("judge_model"))
    worker_explicit = check_model_tier(f"{prefix}: worker_model", raw_input.get("worker_model"))
    mech_explicit = check_model_tier(f"{prefix}: mechanical_model", raw_input.get("mechanical_model"))

    judge = judge_explicit or DEFAULT_JUDGE_MODEL
    worker = worker_explicit or DEFAULT_WORKER_MODEL
    mechanical = mech_explicit or DEFAULT_MECHANICAL_MODEL

    if judge_explicit is None and efforts.get("judge") == "low":
        judge = "flash"
    if worker_explicit is None:
        if efforts.get("worker") == "low":
            worker = "flash_lite"
        elif efforts.get("worker") in ("high", "xhigh", "max") or efforts.get("judge") in ("xhigh", "max"):
            worker = "pro"

    return {"judge": judge, "worker": worker, "mechanical": mechanical}


def model_for(agent_type: str, models: dict[str, str]) -> str:
    if agent_type in JUDGE_TYPES:
        return models["judge"]
    if agent_type in WORKER_TYPES:
        return models["worker"]
    return models["mechanical"]


def effort_record(efforts: dict[str, str | None]) -> dict[str, str]:
    return {
        "judge": efforts.get("judge") or "frontmatter",
        "worker": efforts.get("worker") or "frontmatter",
        "mechanical": "frontmatter",
    }


def resolve_plugin_root(raw_input: dict[str, Any], repo: str) -> str:
    explicit = raw_input.get("plugin_root")
    if isinstance(explicit, str) and explicit.strip():
        return os.path.expanduser(explicit.strip())
    home_plugins = Path.home() / ".gemini" / "config" / "plugins"
    direct = home_plugins / "workflow"
    if (direct / "lib" / "risk-classify-cli.js").is_file():
        return str(direct)
    if home_plugins.is_dir():
        for child in sorted(home_plugins.iterdir()):
            manifest = child / "plugin.json"
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except Exception:
                continue
            if data.get("name") == "workflow" and (child / "lib" / "risk-classify-cli.js").is_file():
                return str(child)
    repo_candidate = Path(repo).resolve() / "antigravity"
    if (repo_candidate / "lib" / "risk-classify-cli.js").is_file():
        return str(repo_candidate)
    return str(direct)


def make_spawner(
    max_agents: int,
    reserve: int,
    models: dict[str, str],
    fallback: str | None,
) -> tuple[Any, dict[str, Any]]:
    state: dict[str, Any] = {"used": 0, "stop": None, "fallbacks": []}

    async def start(
        prompt: str,
        opts: dict[str, Any],
        reserved: bool = False,
        allow_retry_on_error: bool = False,
    ) -> dict[str, Any]:
        limit = max_agents if reserved else max_agents - reserve
        if not reserved and state["stop"]:
            return {"ran": False, "result": None, "errored": False}
        if state["used"] >= limit:
            if not state["stop"]:
                state["stop"] = f"agent cap of {max_agents} reached before {opts['label']}"
                log(f"stopping: {state['stop']}")
            return {"ran": False, "result": None, "errored": False}
        state["used"] += 1
        chosen_model = opts.get("model") or model_for(opts["agent_type"], models)
        try:
            res = await agent(
                prompt,
                schema=opts["schema"],
                role=opts["label"],
                type_name=opts["agent_type"],
                model=chosen_model,
            )
            return {"ran": True, "result": res, "errored": False}
        except Exception as exc:
            if allow_retry_on_error:
                return {"ran": True, "result": None, "errored": True, "error": str(exc)}
            if not state["stop"]:
                state["stop"] = f"{opts['label']} could not start: {exc}"
                log(f"stopping: {state['stop']}")
            return {"ran": False, "result": None, "errored": True}

    async def spawn(prompt: str, opts: dict[str, Any], reserved: bool = False) -> Any:
        can_fallback = bool(fallback and opts["agent_type"] in JUDGE_TYPES)
        first = await start(prompt, opts, reserved, allow_retry_on_error=can_fallback)
        if not first["ran"] or first["result"] is not None or not can_fallback:
            return first["result"]
        log(
            f"{opts['label']} returned no result. A workflow cannot see why; an unavailable model is one cause. "
            f"Retrying once on {fallback}."
        )
        retry_opts = {**opts, "label": f"{opts['label']}:fallback", "model": fallback}
        retry = await start(prompt, retry_opts, reserved, allow_retry_on_error=False)
        state["fallbacks"].append(
            {
                "label": opts["label"],
                "model": fallback,
                "result": "no result" if retry["result"] is None else "ok",
            }
        )
        return retry["result"]

    return spawn, state


def fallback_record(fallback: str | None, state: dict[str, Any]) -> dict[str, Any]:
    return {"model": fallback or "none", "used": state["fallbacks"]}


def rel_path(file_path: Any, repo: str) -> str:
    text = str(file_path or "")
    if repo != "." and text.startswith(repo + "/"):
        text = text[len(repo) + 1 :]
    if text.startswith("./"):
        text = text[2:]
    return text


def normalize_file(file_path: Any, scope_files: list[str], repo: str) -> str:
    rel = rel_path(file_path, repo)
    if not rel.startswith("/"):
        return rel
    for scoped in scope_files or []:
        if rel.endswith("/" + scoped):
            return scoped
    return rel


def scope_text(scope: dict[str, Any], repo: str, base: str) -> str:
    untracked = scope.get("untracked") or []
    tracked = [f for f in scope["files"] if f not in untracked]
    tracked_str = ", ".join(tracked) if tracked else "(no tracked files)"
    untracked_str = f"; untracked new files (read them whole): {', '.join(untracked)}" if untracked else ""
    return (
        f"Repository: {repo}\n"
        f"Change under review: `git diff {base} -- <file>` for {tracked_str}{untracked_str}. "
        "Run git in the repository directory. Review nothing outside these files."
    )


async def resolve_scope(
    spawn: Any,
    paths: list[str],
    repo: str,
    base: str,
    plugin_root: str,
) -> dict[str, Any]:
    paths_str = " ".join(paths) if paths else "(none: the whole uncommitted change)"
    result = await spawn(
        f"Plugin root: {plugin_root}\nRepository: {repo}\nBase ref: {base}\nPaths: {paths_str}",
        {"label": "scope", "phase": "Scope", "agent_type": "workflow-scope", "schema": SCOPE_SCHEMA},
    )
    if not result:
        log("scope agent returned nothing; treating the change as high risk")
        return {
            "risk": "high",
            "signals": [],
            "files": [rel_path(p, repo) for p in paths],
            "untracked": [],
            "error": "scope agent returned nothing",
        }
    if result.get("error"):
        log(f"scope: {result['error']}")
    return {
        "risk": result["risk"],
        "signals": result.get("signals") or [],
        "files": [rel_path(f, repo) for f in (result.get("files") or [])],
        "untracked": [rel_path(f, repo) for f in (result.get("untracked") or [])],
        "lines_changed": result.get("lines_changed"),
        "error": result.get("error"),
    }


def lenses_for(risk: str) -> list[dict[str, str]]:
    return [QUALITY_LENS] if risk == "low" else [QUALITY_LENS, SECURITY_LENS]


async def run_lenses(
    spawn: Any,
    lenses: list[dict[str, str]],
    prompt_for: Any,
    scope: dict[str, Any],
    round_num: int,
    repo: str,
) -> dict[str, Any]:
    async def run_one(lens: dict[str, str]) -> list[dict[str, Any]] | None:
        res = await spawn(
            prompt_for(lens),
            {
                "label": f"lens:{lens['key']}:r{round_num}",
                "phase": "Review",
                "agent_type": lens["agent_type"],
                "schema": FINDINGS_SCHEMA,
            },
        )
        if not res:
            return None
        cleaned: list[dict[str, Any]] = []
        for item in res.get("findings") or []:
            cleaned.append(
                {
                    **item,
                    "title": re.sub(r"^\s*\[ISSUE-\d+\]\s*", "", str(item.get("title") or "")),
                    "file": normalize_file(item.get("file"), scope["files"], repo),
                    "lens": lens["key"],
                }
            )
        return cleaned

    results = await parallel(lenses, run_one)
    missing = [lenses[i]["key"] for i in range(len(lenses)) if results[i] is None]
    if missing:
        log(f"round {round_num}: no result from {', '.join(missing)} lens; that dimension is not covered")
    flat: list[dict[str, Any]] = []
    for batch in results:
        if batch:
            flat.extend(batch)
    return {"findings": flat, "missing": missing}


def lens_stats(
    lenses: list[dict[str, str]],
    findings: list[dict[str, Any]],
    confirmed: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    stats: list[dict[str, Any]] = []
    for lens in lenses:
        key = lens["key"]
        stats.append(
            {
                "lens": key,
                "candidates": sum(1 for f in findings if f.get("lens") == key),
                "blocking": sum(
                    1 for f in findings if f.get("lens") == key and f.get("severity") in BLOCKING
                ),
                "confirmed_only_this_lens": sum(1 for f in confirmed if f.get("lens") == key),
                "confirmed_with_other_lens": sum(
                    1
                    for f in confirmed
                    if f.get("lens") != key and key in str(f.get("lens") or "").split("+")
                ),
            }
        )
    return stats


def split_blocking(findings: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        "blocking": [f for f in findings if f.get("severity") in BLOCKING],
        "notes": [f for f in findings if f.get("severity") not in BLOCKING],
    }


def is_partition(groups: Any, count: int) -> bool:
    if not isinstance(groups, list):
        return False
    seen: set[int] = set()
    for group in groups:
        if not isinstance(group, list) or len(group) == 0:
            return False
        for idx in group:
            if not is_strict_int(idx) or idx < 0 or idx >= count or idx in seen:
                return False
            seen.add(idx)
    return len(seen) == count


async def merge_duplicates(
    spawn: Any,
    candidates: list[dict[str, Any]],
    round_num: int,
) -> list[dict[str, Any]]:
    lens_count = len({f.get("lens") for f in candidates})
    if len(candidates) < 2 or lens_count < 2:
        return candidates

    def brief(item: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {
            "lens": item.get("lens"),
            "severity": item.get("severity"),
            "title": item.get("title"),
            "file": item.get("file"),
            "line": item.get("line"),
            "failure_scenario": item.get("failure_scenario"),
        }
        return out

    listed = [{"index": idx, **brief(f)} for idx, f in enumerate(candidates)]
    result = await spawn(
        f"Group these review findings by underlying defect:\n{json.dumps(listed, indent=2)}",
        {
            "label": f"merge:r{round_num}",
            "phase": "Merge",
            "agent_type": "workflow-finding-merger",
            "schema": MERGE_SCHEMA,
        },
    )
    if not result:
        return candidates
    groups = result.get("groups")
    if not is_partition(groups, len(candidates)):
        log(
            f"round {round_num}: merge result is not an exact partition of the {len(candidates)} findings; "
            "verifying them unmerged"
        )
        return candidates

    merged: list[dict[str, Any]] = []
    for members in groups:
        group = [candidates[i] for i in members]
        top = sorted(group, key=lambda item: RANK.get(item.get("severity", ""), 0), reverse=True)[0]
        if len(group) == 1:
            merged.append(top)
        else:
            seen_lenses: list[str] = []
            for item in group:
                lk = str(item.get("lens") or "")
                if lk and lk not in seen_lenses:
                    seen_lenses.append(lk)
            merged.append(
                {
                    **top,
                    "lens": "+".join(seen_lenses),
                    "merged": len(group),
                    "merged_from": [brief(item) for item in group],
                }
            )
    if len(merged) < len(candidates):
        log(f"round {round_num}: merged {len(candidates)} blocking findings into {len(merged)}")
    return merged


def votes_needed(finding: dict[str, Any], verifiers: int) -> int:
    security = "security" in str(finding.get("lens") or "").split("+")
    if finding.get("severity") == "CRITICAL" or (finding.get("severity") == "MAJOR" and security):
        return verifiers
    return 1


def has_evidence(verdict: Any) -> bool:
    if not isinstance(verdict, dict):
        return False
    ev = verdict.get("evidence")
    if not isinstance(ev, dict):
        return False
    file_ok = isinstance(ev.get("file"), str) and bool(ev["file"].strip())
    line_ok = is_strict_int(ev.get("line")) and ev["line"] > 0
    quote_ok = isinstance(ev.get("quote"), str) and len(ev["quote"].strip()) >= 3
    return file_ok and line_ok and quote_ok


async def verify_findings(
    spawn: Any,
    candidates: list[dict[str, Any]],
    scope: dict[str, Any],
    verifiers: int,
    round_num: int,
    repo: str,
    base: str,
) -> dict[str, list[dict[str, Any]]]:
    assigned = [votes_needed(f, verifiers) for f in candidates]
    votes: list[list[dict[str, Any]]] = [[] for _ in candidates]
    pools: dict[int, list[dict[str, Any]]] = {}
    for idx, finding in enumerate(candidates):
        pools.setdefault(assigned[idx], []).append({"index": idx, **finding})

    jobs: list[dict[str, Any]] = []
    for n_votes, pool in pools.items():
        chunk_idx = 0
        while chunk_idx * VERIFY_BATCH < len(pool):
            chunk = pool[chunk_idx * VERIFY_BATCH : (chunk_idx + 1) * VERIFY_BATCH]
            for vote_num in range(n_votes):
                jobs.append(
                    {
                        "n": n_votes,
                        "c": chunk_idx + 1,
                        "v": vote_num + 1,
                        "chunk": chunk,
                    }
                )
            chunk_idx += 1

    async def run_job(job: dict[str, Any]) -> None:
        chunk = job["chunk"]
        chunk_indices = {item["index"] for item in chunk}
        res = await spawn(
            f"{scope_text(scope, repo, base)}\n\nVerify these findings. Return exactly one verdict per index, "
            f"each quoting the file, line and exact text it rests on.\n\n{json.dumps(chunk, indent=2)}",
            {
                "label": f"verify:r{round_num}.{job['n']}x.{job['c']}.{job['v']}",
                "phase": "Verify",
                "agent_type": "workflow-verifier",
                "schema": VERDICTS_SCHEMA,
            },
        )
        if not res:
            return
        counted: set[int] = set()
        for vd in res.get("verdicts") or []:
            v_idx = vd.get("index")
            if not is_strict_int(v_idx) or v_idx in counted or v_idx not in chunk_indices:
                continue
            counted.add(v_idx)
            votes[v_idx].append(vd)

    if jobs:
        await parallel(jobs, run_job)

    confirmed: list[dict[str, Any]] = []
    refuted: list[dict[str, Any]] = []
    unverified: list[dict[str, Any]] = []

    for idx, finding in enumerate(candidates):
        counted_votes = [v for v in votes[idx] if has_evidence(v)]
        yes = sum(1 for v in counted_votes if v.get("real") is True)
        no = len(counted_votes) - yes
        needed = (assigned[idx] // 2) + 1
        without_ev = len(votes[idx]) - len(counted_votes)
        record = {
            **finding,
            "votes": f"{yes} real, {no} not real, {without_ev} without evidence (of {assigned[idx]})",
            "reasons": [
                f"{v['evidence']['file']}:{v['evidence']['line']} {v['reason']}" for v in counted_votes
            ],
        }
        if yes >= needed:
            confirmed.append(record)
        elif no >= needed:
            refuted.append(record)
        else:
            unverified.append(record)

    if unverified:
        log(
            f"round {round_num}: {len(unverified)} blocking findings got no evidence-backed majority; "
            "returned as unverified"
        )
    return {"confirmed": confirmed, "refuted": refuted, "unverified": unverified}


def lens_prompt(
    lens: dict[str, str],
    scope: dict[str, Any],
    risk: str,
    context: str | None,
    repo: str,
    base: str,
    extra: str = "",
) -> str:
    intent = f"\nIntent of the change: {context}" if context else ""
    checklist = SECURITY_CHECKLIST if (lens["key"] == "quality" and risk == "low") else ""
    return (
        f"{scope_text(scope, repo, base)}{intent}\n\n"
        "Review the change through your lens. Report a finding only with a concrete failure_scenario and an honest "
        "severity: CRITICAL and MAJOR findings are verified and must be fixed; MINOR findings are returned as "
        "non-blocking notes. Give file paths relative to the repository root."
        f"{checklist}{extra}"
    )
