# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Python 3.13+, managed with `uv`. Requires `ANTHROPIC_API_KEY` in a root `.env` file (see `.env.example`).

```bash
uv sync                                          # install dependencies
./run.sh                                         # start the app (use Git Bash on Windows)
cd backend && uv run uvicorn app:app --reload --port 8000   # manual equivalent
```

The server must be started from `backend/`: modules import each other by bare name (`from config import config`), and `../docs`, `../frontend` and `./chroma_db` are relative to the working directory.

Web UI: http://localhost:8000. API docs: http://localhost:8000/docs.

No test suite, linter or frontend build step is configured. The root `main.py` is an unused stub; the entry point is `backend/app.py`.

## Architecture

A RAG chatbot over course transcripts: FastAPI backend, ChromaDB with local sentence-transformers embeddings, Claude for generation, and a static vanilla JS frontend served by the same FastAPI app. `RAGSystem` (`backend/rag_system.py`) wires all components together; tunable settings are in `backend/config.py`.

### Query flow

Retrieval is tool-based: Claude decides whether to search, rather than context being injected into every prompt.

1. `POST /api/query` calls `RAGSystem.query()`, which passes the question, session history and tool definitions to `AIGenerator`.
2. If Claude requests a tool, `ToolManager` runs it and a second Claude call writes the answer. That second call is sent **without tools**, so there is at most one round of tool use; the system prompt also says one search per query. Multi-step searching requires changing both.
3. Sources reach the UI through a side channel, not the model's output: `CourseSearchTool` stores them in `self.last_sources`, and `RAGSystem.query()` reads and then resets them through `ToolManager`. This state is shared across requests. It is currently safe only because the async endpoint makes blocking calls, so making the query path concurrent requires making sources per-request.

To add a tool, subclass `Tool` in `backend/search_tools.py` and register it in `RAGSystem.__init__`. If it sets `last_sources`, note that `get_last_sources()` returns only the first non-empty list. The system prompt in `backend/ai_generator.py` describes search tool usage and may need updating too.

Sessions are in memory only and are lost on restart. History is added to the system prompt as formatted text, not as message turns.

### Vector store

There are two ChromaDB collections:

- `course_catalog`: one entry per course, embedding the title. It resolves fuzzy course names to an exact title, always taking the nearest match with no distance threshold. Lesson titles and links are stored as a JSON string in the `lessons_json` metadata field.
- `course_content`: the text chunks, filtered by `course_title` and `lesson_number`.

The course title is the unique ID across both collections.

### Document ingestion

Files in `docs/` are ingested at server startup. Courses whose title is already stored are skipped, so after editing a document or changing the chunking or embedding settings, delete `backend/chroma_db` and restart.

`DocumentProcessor` expects this format:

```
Course Title: ...
Course Link: ...
Course Instructor: ...

Lesson 0: Title
Lesson Link: ...
<transcript text>
```

`.pdf` and `.docx` files pass the extension filter but are read as plain text, so only `.txt` works properly.

The lesson-chunking code is duplicated: the last lesson is handled by a separate block after the main loop, and the two blocks add different context prefixes to chunks. Changes to chunking need to be made in both.
