"""Shared pytest fixtures for the backend test suite.

These tests exercise three layers of the content-query path:
  - CourseSearchTool.execute            (search_tools.py)
  - AIGenerator tool-calling            (ai_generator.py)
  - RAGSystem content-query handling    (rag_system.py)

Unit tests use lightweight fakes (no network, no real DB). A few integration
tests use the real, already-populated ChromaDB via `real_vector_store` — those
read the DB only, they never mutate or re-ingest it.

Plain (non-fixture) builders live in tests/helpers.py so they can be imported
directly by the test modules.
"""

import os
from dataclasses import replace
from typing import List, Optional
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from config import config as real_app_config
from vector_store import VectorStore
from tests.helpers import (
    StubVectorStore,
    make_populated_results,
    make_empty_results,
    make_error_results,
)

# --------------------------------------------------------------------------- #
# Config / real vector store (integration)
# --------------------------------------------------------------------------- #

# Absolute path to backend/chroma_db so integration fixtures work regardless of
# the working directory pytest happens to run from.
_BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))
_CHROMA_PATH = os.path.join(_BACKEND_DIR, "chroma_db")


@pytest.fixture
def real_config():
    """The application Config, but with CHROMA_PATH pinned to an absolute path."""
    return replace(real_app_config, CHROMA_PATH=_CHROMA_PATH)


@pytest.fixture
def real_vector_store(real_config):
    """A VectorStore backed by the real, populated chroma_db (read-only)."""
    return VectorStore(
        real_config.CHROMA_PATH,
        real_config.EMBEDDING_MODEL,
        real_config.MAX_RESULTS,
    )


# --------------------------------------------------------------------------- #
# Stub vector store fixtures for CourseSearchTool unit tests
# --------------------------------------------------------------------------- #


@pytest.fixture
def stub_store_populated():
    return StubVectorStore(make_populated_results())


@pytest.fixture
def stub_store_empty():
    return StubVectorStore(make_empty_results())


@pytest.fixture
def stub_store_error():
    return StubVectorStore(make_error_results())


# --------------------------------------------------------------------------- #
# API-layer fixtures (FastAPI endpoint tests)
# --------------------------------------------------------------------------- #
#
# We do NOT import backend/app.py for these tests. app.py mounts the frontend
# static directory (`app.mount("/", StaticFiles(directory="../frontend"))`) and
# registers a startup event that loads `../docs` into ChromaDB. Both are
# relative to backend/ and are side effects we neither want nor can guarantee in
# the test environment. Instead we rebuild the exact same request/response
# contract inline against a mocked RAGSystem, so the endpoints are exercised in
# isolation from the vector store, the Anthropic client, and the filesystem.


# Request/response schemas — mirror the pydantic models in backend/app.py.
class _QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


class _Source(BaseModel):
    text: str
    link: Optional[str] = None


class _QueryResponse(BaseModel):
    answer: str
    sources: List[_Source]
    session_id: str


class _CourseStats(BaseModel):
    total_courses: int
    course_titles: List[str]


class _ClearSessionRequest(BaseModel):
    session_id: str


def build_test_app(rag_system):
    """Build a FastAPI app exposing the same API contract as backend/app.py.

    Endpoints are defined inline and delegate to the supplied `rag_system`
    (a mock in tests). No static-file mount and no startup event, so importing
    this never touches ../frontend or ../docs. A stub "/" route stands in for
    the real static index so root-path tests have something to hit.
    """
    app = FastAPI(title="Course Materials RAG System (test)")

    @app.post("/api/query", response_model=_QueryResponse)
    async def query_documents(request: _QueryRequest):
        try:
            session_id = request.session_id
            if not session_id:
                session_id = rag_system.session_manager.create_session()
            answer, sources = rag_system.query(request.query, session_id)
            return _QueryResponse(answer=answer, sources=sources, session_id=session_id)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/api/courses", response_model=_CourseStats)
    async def get_course_stats():
        try:
            analytics = rag_system.get_course_analytics()
            return _CourseStats(
                total_courses=analytics["total_courses"],
                course_titles=analytics["course_titles"],
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.post("/api/session/clear")
    async def clear_session(request: _ClearSessionRequest):
        try:
            rag_system.session_manager.delete_session(request.session_id)
            return {"status": "ok"}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # Stand-in for the mounted static frontend (app.py serves index.html at "/").
    @app.get("/")
    async def root():
        return {"message": "Course Materials RAG System"}

    return app


@pytest.fixture
def mock_rag_system():
    """A MagicMock RAGSystem with the surface the API endpoints use.

    Defaults: query() returns a canned (answer, sources) pair, a new session id
    is minted on demand, and get_course_analytics() returns two courses. Tests
    override these per-case via `.return_value` / `.side_effect`.
    """
    rag = MagicMock()

    rag.session_manager.create_session.return_value = "test-session-1"
    rag.query.return_value = (
        "Computer use lets Claude control a desktop.",
        [
            {
                "text": "Computer Use Course - Lesson 7",
                "link": "https://example.test/cu/7",
            },
        ],
    )
    rag.get_course_analytics.return_value = {
        "total_courses": 2,
        "course_titles": ["Computer Use Course", "MCP Course"],
    }
    return rag


@pytest.fixture
def api_client(mock_rag_system):
    """A FastAPI TestClient wired to the inline test app + mocked RAGSystem."""
    app = build_test_app(mock_rag_system)
    return TestClient(app)
