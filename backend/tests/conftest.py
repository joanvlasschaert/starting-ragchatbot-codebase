import sys
from pathlib import Path

import pytest

# The backend modules import each other by bare name
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rag_system
from config import config
from document_processor import DocumentProcessor
from rag_system import RAGSystem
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
