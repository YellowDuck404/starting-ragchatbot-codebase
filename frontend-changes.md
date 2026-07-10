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

---

# Testing Framework Enhancement — API Layer

Added API-endpoint testing infrastructure to the RAG system's backend test
suite. The existing suite covered unit components (`CourseSearchTool`,
`AIGenerator`, `RAGSystem`) but had no coverage of the FastAPI HTTP layer.

> Note: the task template asks for this to be written to `frontend-changes.md`.
> The endpoints under test (`/api/query`, `/api/courses`, `/`) are the exact
> HTTP contract the frontend (`frontend/script.js`) depends on, so these tests
> protect the frontend↔backend boundary.

## Files changed

| File | Change |
|---|---|
| `pyproject.toml` | Enhanced `[tool.pytest.ini_options]` — added `addopts` and registered markers |
| `backend/tests/conftest.py` | Added an inline FastAPI test-app factory and API fixtures |
| `backend/tests/test_api.py` | **New** — 14 endpoint tests |

## 1. `pyproject.toml` — pytest configuration

The `[tool.pytest.ini_options]` block already had `pythonpath` and `testpaths`.
Added:

- `addopts = "-ra -q --strict-markers --tb=short"`
  - `-ra` — summary of all non-passing outcomes at the end of a run
  - `-q` — quiet, less boilerplate
  - `--strict-markers` — an unregistered `@pytest.mark.*` becomes an error (catches typos)
  - `--tb=short` — compact tracebacks
- `markers` — registered `api` and `integration` so `--strict-markers` accepts them

## 2. `backend/tests/conftest.py` — shared API fixtures

**Why an inline test app instead of importing `backend/app.py`:**
`app.py` mounts `../frontend` as static files and registers a startup event
that loads `../docs` into ChromaDB. Both are relative to `backend/` and are
side effects we cannot guarantee (and don't want) in the test environment.
Importing `app.py` would trigger them.

Added:

- **`build_test_app(rag_system)`** — builds a fresh `FastAPI` app that defines
  `/api/query`, `/api/courses`, `/api/session/clear`, and a stub `/` route
  inline. The endpoints mirror the exact request/response contract of `app.py`
  (same pydantic model shapes) but delegate to the supplied `rag_system` and do
  **no** static mount and **no** startup ingestion.
- **`mock_rag_system`** fixture — a `MagicMock` RAGSystem with sensible defaults
  for `query()`, `session_manager.create_session()`, and
  `get_course_analytics()`. Tests override per-case.
- **`api_client`** fixture — a FastAPI `TestClient` wired to the inline app and
  the mock.

The unit-test fixtures (`stub_store_*`, `real_config`, `real_vector_store`) are
unchanged.

## 3. `backend/tests/test_api.py` — endpoint tests (new, 14 tests)

All tests are marked `@pytest.mark.api` (module-level `pytestmark`).

**`POST /api/query`** (7 tests)
- returns answer + sources + session_id
- mints a new session when none is provided
- reuses a provided session_id and passes it through to `RAGSystem.query`
- empty sources → empty list (general-knowledge answers)
- missing `query` field → 422
- wrong type for `query` → 422
- `RAGSystem.query` raising → 500 with the error message in `detail`

**`GET /api/courses`** (3 tests)
- returns `total_courses` + `course_titles`
- empty catalog → zero/empty
- analytics failure → 500

**`POST /api/session/clear`** (3 tests)
- deletes the session and returns `{"status": "ok"}`
- missing `session_id` → 422
- failure → 500

**`GET /`** (1 test)
- root path is reachable (real app serves the frontend index here)

## Test results

```
backend/tests/test_api.py .............. [14 passed]
Full suite: 37 passed, 2 failed
```

The 14 new API tests **all pass**.

The 2 failures are **pre-existing** and **unrelated** to this change:
`test_content_query_populates_sources` and
`test_execute_against_real_store_returns_content`. Both are integration tests
that query the real `backend/chroma_db`, which is **empty in this worktree**
(0 courses — the app has not been run here to ingest `docs/`). They pass once
the DB is populated by running `./run.sh` (or the manual uvicorn start), which
triggers startup ingestion. No new code touches that path.

---

# Frontend Changes — Dark / Light Theme Toggle

Added a theme toggle button that lets users switch between the existing dark
theme and a new light theme. The choice is persisted across page loads.

## Files changed

### `frontend/index.html`
- Added a fixed-position **theme toggle button** (`#themeToggle`) in the
  top-right of the viewport, before `.container`.
  - Icon-based: an inline **sun** SVG (shown in dark theme) and **moon** SVG
    (shown in light theme). Only the relevant icon is visible; the other is
    faded/rotated out via CSS.
  - Accessible: native `<button>` with `aria-label` and `title`; the SVGs are
    marked `aria-hidden="true"`.
- Bumped cache-busting query strings `style.css?v=13` → `?v=14` and
  `script.js?v=13` → `?v=14`.

### `frontend/style.css`
- **Theming refactor:** the CSS custom properties are now scoped to
  `:root, :root[data-theme="dark"]` (dark stays the default) and a new
  `:root[data-theme="light"]` block provides the **light theme** palette:
  - Light background (`#ffffff`) and surfaces (`#f1f5f9` / `#e2e8f0`).
  - Dark text (`#0f172a` primary, `#475569` secondary) for strong contrast.
  - Adjusted border (`#cbd5e1`), assistant-message, welcome, shadow and
    focus-ring values.
  - New `--code-bg` variable so inline/code blocks read well in both themes.
- Replaced hardcoded `rgba(0,0,0,0.2)` code backgrounds with `var(--code-bg)`.
- Added a **smooth 0.3s transition** on background/color/border for the main
  layout surfaces so theme switches animate rather than snap.
- Added **`.theme-toggle`** styling: circular 44px button, surface background,
  border, shadow, hover lift, and `:focus-visible` focus ring for keyboard
  users. Sun/moon icons cross-fade and rotate when the theme changes.

### `frontend/script.js`
- `initTheme()` runs immediately on load, reading `localStorage.theme`
  (defaulting to `dark`) and setting `data-theme` on `<html>` to avoid a flash.
- `toggleTheme()` flips between `light`/`dark`, updates the `data-theme`
  attribute, and persists the choice to `localStorage`.
- Wired the toggle button's `click` to `toggleTheme()` in
  `setupEventListeners()`. Because it is a native `<button>`, Enter/Space
  already activate it, so it is keyboard-navigable without extra handlers.

## Behaviour
- Default theme: **dark** (unchanged original look).
- Clicking the toggle (or focusing it and pressing Enter/Space) switches themes
  with a smooth transition and swaps the sun/moon icon.
- The selected theme is remembered across reloads and new sessions.
- `data-theme` is applied to the `<html>` element (`document.documentElement`),
  driving all colors through CSS custom properties.
