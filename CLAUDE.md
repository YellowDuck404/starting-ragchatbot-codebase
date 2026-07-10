# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A full-stack Retrieval-Augmented Generation (RAG) system that answers questions about course materials. FastAPI backend + vanilla JS frontend, ChromaDB for vector storage, Anthropic Claude for generation with **tool-based** (agentic) search.

## Commands

Package manager is **uv** (not pip). Python 3.13+.

```bash
uv sync                                          # install dependencies
./run.sh                                          # start the app (preferred)
cd backend && uv run uvicorn app:app --reload --port 8000   # manual start
```

App serves at `http://localhost:8000` (web UI) and `/docs` (API docs).

- **Windows:** run commands from **Git Bash**, not PowerShell/cmd (`run.sh` is bash).
- **API key:** copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. `config.py` calls `load_dotenv()` and reads it.
- There is **no test suite** and no linter configured. `main.py` at the repo root is an unused placeholder — the real entry point is `backend/app.py`.

## Critical: the working directory is `backend/`

The server must run **from inside `backend/`**. Two consequences that break things if ignored:

1. **Imports are flat, not package-relative** — modules do `from vector_store import ...`, `import config`, etc. Running from the repo root fails with `ModuleNotFoundError`.
2. **Relative paths resolve against `backend/`** — `app.py` loads docs from `../docs` and mounts the frontend from `../frontend`; `config.CHROMA_PATH` is `./chroma_db` (i.e. `backend/chroma_db/`).

## Architecture — request flow

A user query flows through these layers (read them together to understand the system):

```
frontend/script.js
  → POST /api/query                       (backend/app.py)
    → RAGSystem.query()                    (backend/rag_system.py — orchestrator)
      → AIGenerator.generate_response()    (backend/ai_generator.py — Claude API + tool loop)
        → Claude decides whether to call the search tool
        → ToolManager.execute_tool()       (backend/search_tools.py)
          → CourseSearchTool.execute()
            → VectorStore.search()          (backend/vector_store.py — ChromaDB)
```

`RAGSystem` (`rag_system.py`) is the central orchestrator: it wires up `DocumentProcessor`, `VectorStore`, `AIGenerator`, `SessionManager`, and `ToolManager` from a single `Config` object, and exposes `query()` and the document-ingestion methods.

## Key design points

**Tool-based (agentic) RAG, not always-retrieve.** Claude is given the `search_course_content` tool and decides per-query whether to search. General-knowledge questions are answered directly; course-specific ones trigger a search. The system prompt in `ai_generator.py` (`SYSTEM_PROMPT`) enforces **one search per query max**. The tool loop in `_handle_tool_execution` makes a first call with tools, executes any tool calls, then makes a second call *without* tools to produce the final answer — so it is single-round tool use.

**Two ChromaDB collections** (`vector_store.py`):
- `course_catalog` — one document per course (title/instructor/lessons metadata). Used to **fuzzy-resolve a course name** to its exact title via vector search before filtering content.
- `course_content` — the chunked lesson text that actually gets searched.

So a search with `course_name="MCP"` first resolves "MCP" → the real course title against `course_catalog`, then filters `course_content` by that title (and optional `lesson_number`).

**Sources are passed via a side channel, not the return value.** `CourseSearchTool.execute()` stashes the sources it used in `self.last_sources`. After `AIGenerator` returns the text answer, `RAGSystem.query()` pulls them via `tool_manager.get_last_sources()` and then calls `reset_sources()`. This is why `query()` returns `(answer, sources)` as a tuple even though the model's text response contains no source data.

**Document ingestion format** (`document_processor.py`). Course docs in `docs/` are expected to start with three header lines:
```
Course Title: ...
Course Link: ...
Course Instructor: ...
```
followed by `Lesson N: <title>` markers (optionally each followed by a `Lesson Link:` line). Text is split into sentence-based chunks (`CHUNK_SIZE`/`CHUNK_OVERLAP`) with lesson/course context prepended to chunks. On startup (`app.py` `startup_event`), everything in `../docs` is loaded, **deduplicated by course title** (existing titles are skipped, not re-embedded).

**Sessions** (`session_manager.py`) are in-memory only (a dict keyed by `session_id`) — history is lost on restart. `MAX_HISTORY` bounds how many exchanges are kept and fed back as conversation context.

## Configuration

All tunables live in `backend/config.py` (a single `@dataclass Config`): `ANTHROPIC_MODEL`, `EMBEDDING_MODEL` (sentence-transformers `all-MiniLM-L6-v2`), `CHUNK_SIZE`, `CHUNK_OVERLAP`, `MAX_RESULTS`, `MAX_HISTORY`, `CHROMA_PATH`. Change behavior here rather than threading parameters through the components — they all take their settings from this object.
