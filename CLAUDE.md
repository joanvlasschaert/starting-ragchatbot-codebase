# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Python 3.13+, managed with `uv`. Requires `ANTHROPIC_API_KEY` in a root `.env` file (see `.env.example`).

```bash
uv sync                                          # install dependencies
./run.sh                                         # start the app (use Git Bash on Windows)
cd backend && uv run uvicorn app:app --reload --port 8000   # manual equivalent
uv run pytest                                    # run the tests (no API key needed)
./scripts/format.sh                              # format Python code with black
./scripts/check.sh                               # check formatting and run the tests; changes no files
```

The server must be started from `backend/`: modules import each other by bare name (`from config import config`), and `../docs`, `../frontend` and `./chroma_db` are relative to the working directory.

Web UI: http://localhost:8000. API docs: http://localhost:8000/docs.

Black is the only code quality tool besides pytest (settings in `pyproject.toml`); run `./scripts/check.sh` before committing. No linter or frontend build step is configured. The root `main.py` is an unused stub; the entry point is `backend/app.py`.

## Plans

Plans must always be detailed and explain the reasoning behind each decision. Use these headings:

- **Overview**: the goal and the chosen approach
- **Current behavior**: how the affected code works today
- **Proposed changes**: grouped by file
- **Implementation steps**: a numbered to-do list
- **Testing**: what to test and how
- **Risks**: what could go wrong and how to handle it

## Architecture

A RAG chatbot over course transcripts: FastAPI backend, ChromaDB with local sentence-transformers embeddings, Claude for generation, and a static vanilla JS frontend served by the same FastAPI app. `RAGSystem` (`backend/rag_system.py`) wires all components together; tunable settings are in `backend/config.py`.

### Query flow

Retrieval is tool-based: Claude decides whether to search, rather than context being injected into every prompt.

1. `POST /api/query` calls `RAGSystem.query()`, which passes the question, session history and tool definitions to `AIGenerator`.
2. If Claude requests a tool, `AIGenerator` runs it through `ToolManager` and sends the result back, for up to `MAX_TOOL_ROUNDS` (2) rounds. After the last round, or as soon as a tool raises an exception, a final request with `tool_choice` set to `none` makes Claude answer. Don't drop or change `tools` or `system` between these requests: the API rejects thinking blocks sent back after such a change. The system prompt also states the two-round limit, so change both together.
3. Sources reach the UI through a side channel, not the model's output: tools add them to `self.last_sources`, building up over a question's tool calls, and `RAGSystem.query()` reads and resets them through `ToolManager`. This state is shared across requests. It is currently safe only because the async endpoint makes blocking calls, so making the query path concurrent requires making sources per-request.

To add a tool, subclass `Tool` in `backend/search_tools.py` and register it in `RAGSystem.__init__`. To show sources, give it a `last_sources` list and call `_add_sources()`; `get_last_sources()` combines the lists of all tools. The system prompt in `backend/ai_generator.py` describes search tool usage and may need updating too.

Sessions are in memory only and are lost on restart. History is added to the system prompt as formatted text, not as message turns.

### Tests

Tests in `backend/tests/` use the real Anthropic SDK against an offline fake API (`fake_anthropic.py`) that enforces documented API rules, such as rejecting retired models. When changing `ANTHROPIC_MODEL`, check the model's rules in the Anthropic docs and update `RETIRED_MODELS` and `CURRENT_MODELS` there.

Endpoint tests use the `client` fixture (`conftest.py`): a separate test app that serves `app.py`'s real routes with a mocked `RAGSystem` (`mock_rag`) and a temporary frontend folder. Use `make_client(rag)` to supply another `RAGSystem`. Import `app` only through these fixtures, since importing it directly opens the real database.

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
