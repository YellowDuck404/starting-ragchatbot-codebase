"""Plain (non-fixture) test helpers: SearchResults builders, a stub vector
store, and fake Anthropic response objects. Imported by conftest.py and by the
test modules (as `from tests.helpers import ...`).
"""

import types

from vector_store import SearchResults

# --------------------------------------------------------------------------- #
# SearchResults builders
# --------------------------------------------------------------------------- #


def make_populated_results():
    """A populated SearchResults with two chunks from one course/lessons."""
    return SearchResults(
        documents=["Chunk about computer use.", "Another chunk about tools."],
        metadata=[
            {"course_title": "Computer Use Course", "lesson_number": 7},
            {"course_title": "Computer Use Course", "lesson_number": 8},
        ],
        distances=[0.1, 0.2],
    )


def make_empty_results():
    """An empty (but not errored) SearchResults."""
    return SearchResults(documents=[], metadata=[], distances=[])


def make_error_results(msg="Search error: something went wrong"):
    """An errored SearchResults, e.g. what the MAX_RESULTS=0 bug produces."""
    return SearchResults.empty(msg)


# --------------------------------------------------------------------------- #
# Stub vector store for CourseSearchTool unit tests
# --------------------------------------------------------------------------- #


class StubVectorStore:
    """Minimal stand-in for VectorStore used to unit-test CourseSearchTool.

    `search()` records how it was called and returns a preset SearchResults.
    `get_lesson_link()` returns a deterministic fake link.
    """

    def __init__(self, results):
        self._results = results
        self.search_calls = []

    def search(self, query, course_name=None, lesson_number=None, limit=None):
        self.search_calls.append(
            {
                "query": query,
                "course_name": course_name,
                "lesson_number": lesson_number,
                "limit": limit,
            }
        )
        return self._results

    def get_lesson_link(self, course_title, lesson_number):
        return f"https://example.test/{course_title}/lesson/{lesson_number}"


# --------------------------------------------------------------------------- #
# Fake Anthropic response objects for AIGenerator / RAGSystem tests
# --------------------------------------------------------------------------- #


def text_block(text):
    """A fake Anthropic 'text' content block."""
    return types.SimpleNamespace(type="text", text=text)


def tool_use_block(name, tool_input, block_id="tool_1"):
    """A fake Anthropic 'tool_use' content block."""
    return types.SimpleNamespace(
        type="tool_use", name=name, input=tool_input, id=block_id
    )


def make_response(content, stop_reason="end_turn"):
    """A fake Anthropic Message with a `.content` list and `.stop_reason`."""
    return types.SimpleNamespace(content=content, stop_reason=stop_reason)
