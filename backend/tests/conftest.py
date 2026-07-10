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

import pytest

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
