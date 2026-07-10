# Code Quality Tooling — Changes

Feature: **Add essential code quality tools to the development workflow.** Set up Black
for automatic code formatting, apply consistent formatting across the codebase, and add
development scripts for running quality checks.

## Note on scope

The feature request named **Black**, which is a **Python** code formatter — it does not
format front-end assets (HTML / JS / CSS). Black's only valid target in this repo is the
Python code under `backend/` (plus the root `main.py`). This document records the tooling
that was added, per the "write changes to `frontend-changes.md`" instruction. No front-end
source files (`frontend/index.html`, `frontend/script.js`, `frontend/style.css`) were
modified — Black cannot process them.

## What changed

### 1. `pyproject.toml` — tool + config
- Added `black>=25.1.0` to the `[dependency-groups].dev` group.
- Added a `[tool.black]` section:
  - `line-length = 88` (Black's default)
  - `target-version = ["py313"]` (matches `requires-python = ">=3.13"`)
  - `include = '\.pyi?$'`

### 2. `scripts/` — new development scripts
Three executable Bash scripts (run from the repo root with Git Bash):

| Script | What it does |
|---|---|
| `scripts/format.sh` | Runs `black backend/ main.py` — auto-formats all Python. |
| `scripts/lint.sh` | Runs `black --check --diff …` — verifies formatting **without** writing changes; exits non-zero if any file would be reformatted. Suitable for CI / pre-commit. |
| `scripts/quality.sh` | Full quality gate: Black formatting check **followed by** the `pytest` suite. |

### 3. Codebase formatting pass
Ran Black across the codebase. **13 files reformatted**, 3 already compliant:

- `backend/ai_generator.py`
- `backend/app.py`
- `backend/config.py`
- `backend/document_processor.py`
- `backend/models.py`
- `backend/rag_system.py`
- `backend/search_tools.py`
- `backend/session_manager.py`
- `backend/vector_store.py`
- `backend/tests/conftest.py`
- `backend/tests/helpers.py`
- `backend/tests/test_ai_generator.py`
- `backend/tests/test_search_tools.py`

Changes are whitespace / quote-style / line-wrapping only — no logic changes.

### 4. `README.md` — documentation
Added a **Code Quality** section documenting Black, the config location, the three dev
scripts, and the `uv sync --group dev` setup step.

## Verification

- `uv run black --check backend/ main.py` → **all 16 files pass**, no reformatting needed.
- `uv run pytest` → **23 passed**, 2 failed.
  - The 2 failures (`test_execute_against_real_store_returns_content`,
    `test_content_query_populates_sources`) are **pre-existing and environment-dependent**
    — they require a populated ChromaDB / embeddings not present in this worktree. Confirmed
    they fail identically on the original, pre-formatting code (`git stash` comparison).
    Black introduced **zero regressions**.
- `./scripts/lint.sh` and `./scripts/format.sh` both run cleanly.

## How to use

```bash
uv sync --group dev     # one-time: install Black + test tools
./scripts/format.sh     # auto-format before committing
./scripts/lint.sh       # verify formatting in CI (no writes)
./scripts/quality.sh    # formatting check + full test suite
```
