# Deep Search

AI-powered deep research application using **LangChain Deep Agents SDK**, **SvelteKit**, and **SearXNG**.

## Architecture

```
SvelteKit UI  ──SSE stream──►  FastAPI backend  ──►  Research Orchestrator (Deep Agent)
                                                           │
                                                           ├── Built-in: write_todos, write_file, read_file, …
                                                           ├── Tools:    searxng_search, fetch_webpage
                                                           │
                                                           ├── Subagent: deep-researcher
                                                           │     └── searxng_search + fetch_webpage
                                                           ├── Subagent: news-researcher
                                                           │     └── searxng_news_search + fetch_webpage
                                                           ├── Subagent: science-researcher
                                                           │     └── searxng_science_search + searxng_search + fetch_webpage
                                                           ├── Subagent: report-writer
                                                           │     └── (filesystem tools only)
                                                           └── general-purpose (built-in)
                                                       
                                                       Backend: CompositeBackend
                                                         ├── StateBackend (ephemeral per-thread)
                                                         └── StoreBackend at /memories/ (persistent)
                                                       
                                                       LLM: llama.cpp (gpt-oss 20b)
```

The orchestrator agent autonomously:
1. Plans research tasks with `write_todos`
2. Delegates to specialized subagents (research, news, science, writing)
3. Each subagent searches the web, reads pages, and takes notes in isolation
4. Subagent results return to the orchestrator without context bloat
5. Synthesizes a comprehensive Markdown answer with citations

Persistent memory at `/memories/` survives across threads via `StoreBackend`.

Results are streamed in real-time via SSE — thoughts, tool calls, subagent lifecycle, and the final answer.

## Backend Structure

```
backend/
  agents/
    __init__.py          # Exports create_research_agent
    orchestrator.py      # Main deep agent with subagents, CompositeBackend, checkpointer
    subagents.py         # Subagent definitions (deep-researcher, news, science, writer)
  tools/
    __init__.py          # Exports all tools
    search.py            # SearXNG search tools (general, news, science)
    web.py               # Webpage content fetcher
  config.py              # Pydantic settings from .env
  main.py                # FastAPI app with SSE streaming + thread support
```

## Setup

### Prerequisites
- Python 3.11+
- Node.js 18+
- llama.cpp server running with `gpt-oss-20b` (OpenAI-compatible API at `http://localhost:8080/v1`)

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Edit `backend/.env` to configure:
```env
LLAMA_CPP_BASE_URL=http://localhost:8080/v1
LLAMA_CPP_API_KEY=not-needed
MODEL_NAME=gpt-oss-20b
SEARXNG_URL=https://search.home.sskcloud.com
```

### Frontend

```bash
cd frontend
npm install
```

## Running

**Terminal 1 — Backend:**
```bash
./start-backend.sh
# or: cd backend && source .venv/bin/activate && uvicorn main:app --reload
```

**Terminal 2 — Frontend:**
```bash
./start-frontend.sh
# or: cd frontend && npm run dev
```

Open **http://localhost:5173** in your browser.

## Deep Agents SDK Features Used

| Feature | How it's used |
|---------|---------------|
| **Subagents** | 4 specialized subagents for research, news, science, and writing |
| **CompositeBackend** | StateBackend (ephemeral) + StoreBackend at `/memories/` (persistent) |
| **MemorySaver** | Thread-based checkpointing for conversation continuity |
| **InMemoryStore** | Cross-thread persistent storage for long-term memory |
| **write_todos** | Built-in planning tool for task decomposition |
| **Filesystem tools** | write_file, read_file, edit_file, ls, glob, grep |
| **Summarization** | Automatic context compression for long sessions |
| **Context offloading** | Large tool results auto-offloaded to filesystem |

## SSE Event Types

| Event | Description |
|-------|-------------|
| `thread` | Thread ID for the conversation |
| `thought` | Streaming LLM reasoning tokens (shown live, with agent name) |
| `source` | Search queries & URLs being fetched (with category and agent) |
| `tool` | Tool calls — planning, file ops, delegation |
| `subagent` | Subagent lifecycle — `active` when delegated, `complete` when done |
| `answer` | Final synthesized Markdown answer |
| `done` | Stream complete |
| `error` | Error message |
