"""Content questions end to end, with the app's own config.

Only the Anthropic API is fake; tools, embeddings and vector search are real.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import config
from fake_anthropic import RETIRED_MODELS, FakeAnthropicAPI

SEARCH = ("search_course_content", {"query": "How do feathers keep the bird warm?"})
OUTLINE = ("get_course_outline", {"course_title": "penguin"})
FEATHERS = {
    "label": "Penguin Biology - Lesson 1",
    "url": "https://example.com/penguins/1",
}


def test_configured_model_is_not_retired():
    assert config.ANTHROPIC_MODEL not in RETIRED_MODELS


def test_search_returns_several_results():
    assert config.MAX_RESULTS > 0


def test_content_question_returns_answer_and_sources(make_rag):
    api = FakeAnthropicAPI([[SEARCH]])
    answer, sources = make_rag(api).query("How do feathers keep penguins warm?")
    assert answer == "Final answer."
    assert FEATHERS in sources
    tool_result = api.requests[1]["messages"][-1]["content"][0]["content"]
    assert "waterproof" in tool_result


def test_outline_question(make_rag):
    api = FakeAnthropicAPI([[OUTLINE]])
    _, sources = make_rag(api).query("Outline of the penguin course?")
    assert (
        "Lesson 1: Feathers" in api.requests[1]["messages"][-1]["content"][0]["content"]
    )
    assert sources == [
        {"label": "Penguin Biology", "url": "https://example.com/penguins"}
    ]


def test_outline_then_search_combines_sources(make_rag):
    api = FakeAnthropicAPI([[OUTLINE], [SEARCH]])
    answer, sources = make_rag(api).query(
        "Which course covers the topic of penguin lesson 1?"
    )
    assert answer == "Final answer."
    assert (
        "Lesson 1: Feathers" in api.requests[1]["messages"][-1]["content"][0]["content"]
    )
    assert "waterproof" in api.requests[2]["messages"][-1]["content"][0]["content"]
    assert {
        "label": "Penguin Biology",
        "url": "https://example.com/penguins",
    } in sources
    assert FEATHERS in sources


def test_general_question_has_no_sources(make_rag):
    assert make_rag(FakeAnthropicAPI()).query("What is 2 + 2?") == ("Final answer.", [])


def test_follow_up_question_includes_history(make_rag):
    api = FakeAnthropicAPI([[SEARCH]])
    rag = make_rag(api)
    session = rag.session_manager.create_session()
    rag.query("First question", session)
    rag.query("Second question", session)
    assert "User: First question\nAssistant: Final answer." in api.requests[2]["system"]


def test_failed_query_does_not_leak_sources_into_the_next(make_rag, monkeypatch):
    rag = make_rag(FakeAnthropicAPI())

    def fail_after_search(**kwargs):
        rag.search_tool.execute("feathers")
        raise RuntimeError("API down")

    with monkeypatch.context() as patch:
        patch.setattr(rag.ai_generator, "generate_response", fail_after_search)
        with pytest.raises(RuntimeError):
            rag.query("How do feathers work?")
    monkeypatch.setattr(rag.ai_generator, "generate_response", lambda **kwargs: "4")
    assert rag.query("What is 2 + 2?") == ("4", [])


def test_query_endpoint_answers_a_content_question(make_rag, monkeypatch, tmp_path):
    """The UI shows 'Query failed' whenever this endpoint returns an error"""
    # Importing app builds a RAGSystem, so keep it away from the real database.
    # Its paths are relative to backend/.
    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    monkeypatch.setattr(config, "CHROMA_PATH", str(tmp_path / "chroma"))
    rag = make_rag(FakeAnthropicAPI([[SEARCH]]))
    import app

    monkeypatch.setattr(app, "rag_system", rag)

    response = TestClient(app.app).post(
        "/api/query", json={"query": "How do feathers work?"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["answer"] == "Final answer."
    assert FEATHERS in response.json()["sources"]
