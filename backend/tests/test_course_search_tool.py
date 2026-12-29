"""CourseSearchTool.execute: what it returns and which sources it records"""

import pytest

from search_tools import CourseSearchTool
from vector_store import SearchResults


class StubStore:
    """Returns fixed results and records how it was called"""

    def __init__(self, results):
        self.results = results
        self.calls = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        return self.results

    def get_lesson_link(self, course_title, lesson_number):
        return f"https://example.com/{lesson_number}"


def results(*rows):
    return SearchResults(
        documents=[text for text, _, _ in rows],
        metadata=[{"course_title": c, "lesson_number": n} for _, c, n in rows],
        distances=[0.1] * len(rows),
    )


EMPTY = SearchResults([], [], [])


def test_passes_filters_to_the_store():
    store = StubStore(EMPTY)
    CourseSearchTool(store).execute("q", course_name="MCP", lesson_number=2)
    assert store.calls == [{"query": "q", "course_name": "MCP", "lesson_number": 2}]


def test_formats_each_result_with_course_and_lesson():
    tool = CourseSearchTool(StubStore(results(("one", "A", 0), ("two", "B", None))))
    assert tool.execute("q") == "[A - Lesson 0]\none\n\n[B]\ntwo"


def test_records_each_lesson_once_as_a_source():
    tool = CourseSearchTool(
        StubStore(results(("one", "A", 1), ("two", "A", 1), ("three", "B", None)))
    )
    tool.execute("q")
    assert tool.last_sources == [
        {"label": "A - Lesson 1", "url": "https://example.com/1"},
        {"label": "B", "url": None},
    ]


def test_returns_the_store_error():
    tool = CourseSearchTool(StubStore(SearchResults.empty("Search error: boom")))
    assert tool.execute("q") == "Search error: boom"


@pytest.mark.parametrize(
    "filters, expected",
    [
        ({}, "No relevant content found."),
        ({"course_name": "MCP"}, "No relevant content found in course 'MCP'."),
        ({"lesson_number": 3}, "No relevant content found in lesson 3."),
        ({"lesson_number": 0}, "No relevant content found in lesson 0."),
    ],
)
def test_empty_result_names_the_filters(filters, expected):
    assert CourseSearchTool(StubStore(EMPTY)).execute("q", **filters) == expected


@pytest.mark.parametrize("second", [EMPTY, SearchResults.empty("Search error: boom")])
def test_search_without_results_keeps_earlier_sources(second):
    """One question can take two searches; RAGSystem resets sources between questions"""
    store = StubStore(results(("one", "A", 1)))
    tool = CourseSearchTool(store)
    tool.execute("first")
    store.results = second
    tool.execute("second")
    assert [s["label"] for s in tool.last_sources] == ["A - Lesson 1"]


def test_sources_build_up_without_duplicates():
    store = StubStore(results(("one", "A", 1)))
    tool = CourseSearchTool(store)
    tool.execute("first")
    store.results = results(("one", "A", 1), ("two", "B", 2))
    tool.execute("second")
    assert [s["label"] for s in tool.last_sources] == ["A - Lesson 1", "B - Lesson 2"]


# With the real vector store and the app's settings


def test_real_search_finds_the_relevant_lesson(vector_store):
    tool = CourseSearchTool(vector_store)
    output = tool.execute("How do feathers keep the bird warm?")
    assert output.startswith("[Penguin Biology - Lesson 1]")
    assert "waterproof" in output
    assert tool.last_sources[0] == {
        "label": "Penguin Biology - Lesson 1",
        "url": "https://example.com/penguins/1",
    }


def test_real_search_resolves_a_partial_course_name(vector_store):
    output = CourseSearchTool(vector_store).execute(
        "introduction", course_name="sourdough"
    )
    assert "[Baking Sourdough Bread - Lesson 1]" in output
    assert "Penguin" not in output


def test_real_search_filters_on_lesson_zero(vector_store):
    output = CourseSearchTool(vector_store).execute("feathers", lesson_number=0)
    assert output.startswith("[Penguin Biology - Lesson 0]")
    assert "Lesson 1" not in output
