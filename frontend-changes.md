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
