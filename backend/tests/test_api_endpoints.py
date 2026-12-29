"""HTTP behavior of the endpoints in app.py, with a mocked RAGSystem"""

import pytest

# POST /api/query


def test_query_returns_answer_sources_and_session(client, mock_rag):
    response = client.post("/api/query", json={"query": "What do feathers do?"})
    assert response.status_code == 200
    assert response.json() == {
        "answer": "Feathers trap air.",
        "sources": [
            {
                "label": "Penguin Biology - Lesson 1",
                "url": "https://example.com/penguins/1",
            }
        ],
        "session_id": "session_1",
    }
    mock_rag.query.assert_called_once_with("What do feathers do?", "session_1")


def test_query_keeps_the_given_session(client, mock_rag):
    response = client.post(
        "/api/query", json={"query": "And wings?", "session_id": "session_7"}
    )
    assert response.json()["session_id"] == "session_7"
    mock_rag.query.assert_called_once_with("And wings?", "session_7")
    assert mock_rag.session_manager.sessions == {}  # no extra session was created


def test_queries_without_a_session_get_separate_ones(client):
    first, second = (
        client.post("/api/query", json={"query": "Hi"}).json() for _ in range(2)
    )
    assert first["session_id"] != second["session_id"]


def test_query_without_sources(client, mock_rag):
    mock_rag.query.return_value = ("4", [])
    response = client.post("/api/query", json={"query": "What is 2 + 2?"})
    assert response.status_code == 200
    assert response.json()["sources"] == []


def test_query_source_without_a_link(client, mock_rag):
    mock_rag.query.return_value = ("Answer", [{"label": "Penguin Biology"}])
    response = client.post("/api/query", json={"query": "Hi"})
    assert response.json()["sources"] == [{"label": "Penguin Biology", "url": None}]


@pytest.mark.parametrize(
    "body", [{}, {"query": None}, {"query": 5}, {"session_id": "session_1"}]
)
def test_query_rejects_an_invalid_body(client, mock_rag, body):
    response = client.post("/api/query", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "query"]
    mock_rag.query.assert_not_called()


def test_query_rejects_malformed_json(client, mock_rag):
    response = client.post(
        "/api/query", content="{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    mock_rag.query.assert_not_called()


def test_query_failure_returns_500_with_the_reason(client, mock_rag):
    mock_rag.query.side_effect = RuntimeError("API down")
    response = client.post("/api/query", json={"query": "Hi"})
    assert response.status_code == 500
    assert response.json() == {"detail": "API down"}


def test_query_only_accepts_post(client):
    assert client.get("/api/query").status_code != 200


# GET /api/courses


def test_courses_returns_count_and_titles(client):
    response = client.get("/api/courses")
    assert response.status_code == 200
    assert response.json() == {
        "total_courses": 2,
        "course_titles": ["Penguin Biology", "Baking Sourdough Bread"],
    }


def test_courses_with_an_empty_catalog(client, mock_rag):
    mock_rag.get_course_analytics.return_value = {
        "total_courses": 0,
        "course_titles": [],
    }
    response = client.get("/api/courses")
    assert response.status_code == 200
    assert response.json() == {"total_courses": 0, "course_titles": []}


def test_courses_failure_returns_500_with_the_reason(client, mock_rag):
    mock_rag.get_course_analytics.side_effect = RuntimeError("Database unavailable")
    response = client.get("/api/courses")
    assert response.status_code == 500
    assert response.json() == {"detail": "Database unavailable"}


# DELETE /api/sessions/{session_id}


def test_delete_session_removes_only_that_session(client, mock_rag):
    sessions = mock_rag.session_manager
    old, other = sessions.create_session(), sessions.create_session()
    response = client.delete(f"/api/sessions/{old}")
    assert response.status_code == 204
    assert response.content == b""
    assert list(sessions.sessions) == [other]


def test_delete_unknown_session_succeeds(client):
    assert client.delete("/api/sessions/missing").status_code == 204


# GET / (static frontend)


def test_root_serves_the_frontend_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Test page" in response.text


def test_missing_static_file_returns_404(client):
    assert client.get("/missing.js").status_code == 404
