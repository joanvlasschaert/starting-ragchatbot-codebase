import importlib
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import rag_system
from config import config
from document_processor import DocumentProcessor
from rag_system import RAGSystem
from session_manager import SessionManager
from vector_store import VectorStore

COURSES = {
    "penguins.txt": """Course Title: Penguin Biology
Course Link: https://example.com/penguins
Course Instructor: Ada

Lesson 0: Welcome
Lesson Link: https://example.com/penguins/0
Welcome to the course. We will study penguins and their habitats.

Lesson 1: Feathers
Lesson Link: https://example.com/penguins/1
Penguin feathers are dense and waterproof. They trap air to keep the bird warm.
""",
    "bread.txt": """Course Title: Baking Sourdough Bread
Course Link: https://example.com/bread
Course Instructor: Bob

Lesson 1: Starter
Lesson Link: https://example.com/bread/1
A sourdough starter is flour and water fermented by wild yeast.
""",
}


@pytest.fixture(scope="session")
def vector_store(tmp_path_factory):
    """A real vector store in a temporary folder, using the app's settings"""
    folder = tmp_path_factory.mktemp("rag")
    store = VectorStore(
        str(folder / "chroma"), config.EMBEDDING_MODEL, config.MAX_RESULTS
    )
    processor = DocumentProcessor(config.CHUNK_SIZE, config.CHUNK_OVERLAP)
    for name, text in COURSES.items():
        path = folder / name
        path.write_text(text, encoding="utf-8")
        course, chunks = processor.process_course_document(str(path))
        store.add_course_metadata(course)
        store.add_course_content(chunks)
    return store


@pytest.fixture
def make_rag(vector_store, monkeypatch):
    """Build a RAGSystem with the app's config, the test store and a fake API"""

    def build(api):
        monkeypatch.setattr(rag_system, "VectorStore", lambda *args: vector_store)
        rag = RAGSystem(config)
        rag.ai_generator.client = api.client()
        return rag

    return build


@pytest.fixture
def mock_rag():
    """A RAGSystem stand-in with canned results and real sessions"""
    rag = Mock(spec=RAGSystem)
    rag.session_manager = SessionManager(config.MAX_HISTORY)
    rag.query.return_value = (
        "Feathers trap air.",
        [
            {
                "label": "Penguin Biology - Lesson 1",
                "url": "https://example.com/penguins/1",
            }
        ],
    )
    rag.get_course_analytics.return_value = {
        "total_courses": 2,
        "course_titles": ["Penguin Biology", "Baking Sourdough Bread"],
    }
    return rag


@pytest.fixture
def make_client(monkeypatch, tmp_path):
    """Build an HTTP client for a test app that serves app.py's routes with a given RAGSystem.

    The routes are the real ones, so the tests can't drift from app.py. Only its
    surroundings are replaced: importing app.py doesn't open the real database,
    and a temporary folder stands in for ../frontend.
    """
    (tmp_path / "backend").mkdir()
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "index.html").write_text(
        "<h1>Test page</h1>", encoding="utf-8"
    )
    # The static files path is relative, and is resolved again on each request
    monkeypatch.chdir(tmp_path / "backend")

    with monkeypatch.context() as patch:
        patch.setattr(rag_system, "RAGSystem", Mock())
        app_module = importlib.import_module("app")

    def build(rag):
        monkeypatch.setattr(app_module, "rag_system", rag)
        return TestClient(FastAPI(routes=list(app_module.app.routes)))

    return build


@pytest.fixture
def client(make_client, mock_rag):
    """An HTTP client whose RAGSystem is `mock_rag`"""
    return make_client(mock_rag)
