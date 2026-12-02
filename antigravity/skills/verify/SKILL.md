---
name: verify
description: >-
  Run a structured verification loop on current changes across build, types, lint, test,
  security, and git diff phases. Triggered by /verify or when checking readiness of changes.
---

# /verify — Verification Loop

Run a structured verification pass on uncommitted changes across build, type-check, lint,
tests, dependency security audit, and diff summary.

## Phases

| Phase | Purpose | Typical Commands |
|---|---|---|
| `build` | Compile / syntax check | `npm run build`, `composer validate`, `python3 -m py_compile <files>`, `cargo check` |
| `type` | Static type check | `npx tsc --noEmit`, `vendor/bin/phpstan analyse`, `mypy` |
| `lint` | Style / linter check | `npx eslint`, `vendor/bin/phpcs`, `ruff check` |
| `test` | Automated test suite | `npm test`, `vendor/bin/phpunit`, `pytest`, `cargo test` |
| `security` | Dependency audit | `npm audit --audit-level=high`, `composer audit`, `pip-audit` |
| `diff` | Working-tree summary | `git status --short`, `git diff --stat` |

## Steps

1. Detect the project stack (`package.json`, `tsconfig.json`, `composer.json`, `pyproject.toml`, `Cargo.toml`)
   and changed files (`git status --short`).
2. Run each applicable phase (or only `--phase=<name>` if the user requested a single phase) using `run_command`.
3. Record `PASS`, `FAIL`, or `WARN`, elapsed time, and actionable error lines per phase.
4. Present a concise phase table followed by blocking issues and concrete next steps.
