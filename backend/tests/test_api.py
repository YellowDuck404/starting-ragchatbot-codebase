"""API endpoint tests for the FastAPI layer (contract mirrored from app.py).

These tests hit the endpoints through a FastAPI TestClient wired to an inline
test app (see conftest.build_test_app) and a mocked RAGSystem. They assert the
HTTP contract only — status codes, request validation, response shape, and that
the endpoint delegates to RAGSystem with the right arguments. The RAG pipeline,
vector store, Anthropic client, and filesystem are never touched.

Why an inline app instead of importing backend/app.py: app.py mounts
../frontend as static files and loads ../docs on startup. Both are relative to
backend/ and would fail or mutate state during import in the test environment.
"""

import pytest

pytestmark = pytest.mark.api


# --------------------------------------------------------------------------- #
# POST /api/query
# --------------------------------------------------------------------------- #


def test_query_returns_answer_sources_and_session(api_client, mock_rag_system):
    resp = api_client.post("/api/query", json={"query": "What is computer use?"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "Computer use lets Claude control a desktop."
    assert body["sources"] == [
        {"text": "Computer Use Course - Lesson 7", "link": "https://example.test/cu/7"}
    ]
    assert body["session_id"] == "test-session-1"


def test_query_creates_session_when_none_provided(api_client, mock_rag_system):
    """No session_id in the request -> a new session is minted and returned."""
    resp = api_client.post("/api/query", json={"query": "hello"})

    assert resp.status_code == 200
    mock_rag_system.session_manager.create_session.assert_called_once()
    assert resp.json()["session_id"] == "test-session-1"


def test_query_reuses_provided_session(api_client, mock_rag_system):
    """A supplied session_id is passed through and no new session is created."""
    resp = api_client.post(
        "/api/query", json={"query": "hello", "session_id": "sess-abc"}
    )

    assert resp.status_code == 200
    assert resp.json()["session_id"] == "sess-abc"
    mock_rag_system.session_manager.create_session.assert_not_called()
    mock_rag_system.query.assert_called_once_with("hello", "sess-abc")


def test_query_with_empty_sources_returns_empty_list(api_client, mock_rag_system):
    """A general-knowledge answer has no sources; the field is an empty list."""
    mock_rag_system.query.return_value = ("Python is a language.", [])

    resp = api_client.post("/api/query", json={"query": "What is Python?"})

    assert resp.status_code == 200
    assert resp.json()["sources"] == []


def test_query_missing_query_field_is_422(api_client):
    """The `query` field is required; omitting it is a validation error."""
    resp = api_client.post("/api/query", json={"session_id": "x"})

    assert resp.status_code == 422


def test_query_wrong_type_is_422(api_client):
    resp = api_client.post("/api/query", json={"query": 123})

    assert resp.status_code == 422


def test_query_rag_failure_returns_500(api_client, mock_rag_system):
    """An exception from RAGSystem.query surfaces as HTTP 500 with its message."""
    mock_rag_system.query.side_effect = RuntimeError("boom in the pipeline")

    resp = api_client.post("/api/query", json={"query": "anything"})

    assert resp.status_code == 500
    assert "boom in the pipeline" in resp.json()["detail"]


# --------------------------------------------------------------------------- #
# GET /api/courses
# --------------------------------------------------------------------------- #


def test_courses_returns_stats(api_client, mock_rag_system):
    resp = api_client.get("/api/courses")

    assert resp.status_code == 200
    body = resp.json()
    assert body["total_courses"] == 2
    assert body["course_titles"] == ["Computer Use Course", "MCP Course"]


def test_courses_empty_catalog(api_client, mock_rag_system):
    mock_rag_system.get_course_analytics.return_value = {
        "total_courses": 0,
        "course_titles": [],
    }

    resp = api_client.get("/api/courses")

    assert resp.status_code == 200
    assert resp.json() == {"total_courses": 0, "course_titles": []}


def test_courses_failure_returns_500(api_client, mock_rag_system):
    mock_rag_system.get_course_analytics.side_effect = RuntimeError("db down")

    resp = api_client.get("/api/courses")

    assert resp.status_code == 500
    assert "db down" in resp.json()["detail"]


# --------------------------------------------------------------------------- #
# POST /api/session/clear
# --------------------------------------------------------------------------- #


def test_clear_session_deletes_and_acks(api_client, mock_rag_system):
    resp = api_client.post("/api/session/clear", json={"session_id": "sess-abc"})

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    mock_rag_system.session_manager.delete_session.assert_called_once_with("sess-abc")


def test_clear_session_missing_id_is_422(api_client):
    resp = api_client.post("/api/session/clear", json={})

    assert resp.status_code == 422


def test_clear_session_failure_returns_500(api_client, mock_rag_system):
    mock_rag_system.session_manager.delete_session.side_effect = RuntimeError("nope")

    resp = api_client.post("/api/session/clear", json={"session_id": "x"})

    assert resp.status_code == 500
    assert "nope" in resp.json()["detail"]


# --------------------------------------------------------------------------- #
# GET / (root)
# --------------------------------------------------------------------------- #


def test_root_is_reachable(api_client):
    """The root path is served (real app mounts the frontend here)."""
    resp = api_client.get("/")

    assert resp.status_code == 200
