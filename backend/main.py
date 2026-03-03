import json
import uuid

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agents import create_research_agent
from db import init_db, create_session, add_message, list_sessions, get_session, delete_session, update_session_title, get_session_files, read_session_file

# Initialize database on import
init_db()

app = FastAPI(title="Deep Search API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Compile the graph once at startup (thread-safe via checkpointer)
search_agent = create_research_agent()

# Known search tools — mapped to SSE source events
_SEARCH_TOOLS = {"searxng_search", "searxng_news_search", "searxng_science_search"}


class SearchRequest(BaseModel):
    query: str
    thread_id: str | None = None
    session_id: str | None = None


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@app.post("/api/search")
async def search(request: SearchRequest):
    thread_id = request.thread_id or str(uuid.uuid4())

    # Create or reuse session
    session_id = request.session_id
    if not session_id:
        title = request.query[:80]
        session = create_session(thread_id, title)
        session_id = session["id"]

    # Save user message
    add_message(session_id, "user", request.query)

    async def event_stream():
        last_ai_content = ""
        current_agent = "research-orchestrator"
        sources_collected: list[str] = []
        answer_buffer = ""

        try:
            yield _sse({"type": "thread", "thread_id": thread_id, "session_id": session_id})

            async for event in search_agent.astream_events(
                {"messages": [{"role": "user", "content": request.query}]},
                version="v2",
                config={"configurable": {"thread_id": thread_id}, "recursion_limit": 150},
            ):
              try:
                kind = event["event"]
                name = event.get("name", "")
                metadata = event.get("metadata", {})
                agent_name = metadata.get("lc_agent_name", "")

                if agent_name and agent_name != current_agent:
                    current_agent = agent_name
                    yield _sse({
                        "type": "subagent",
                        "agent": agent_name,
                        "status": "active",
                    })

                # ── LLM tokens ──────────────────────────────────────
                if kind == "on_chat_model_stream":
                    chunk = event["data"].get("chunk")
                    if chunk:
                        content = getattr(chunk, "content", "") or ""
                        if content and isinstance(content, str):
                            src_agent = agent_name or current_agent
                            yield _sse({
                                "type": "thought",
                                "content": content,
                                "agent": src_agent,
                            })
                            # Stream potential answer tokens from orchestrator
                            if src_agent in ("", "research-orchestrator"):
                                answer_buffer += content
                                yield _sse({
                                    "type": "answer_token",
                                    "content": content,
                                })

                # ── Final AI message (no tool calls) ────────────────
                elif kind == "on_chat_model_end":
                    output = event["data"].get("output")
                    if output:
                        content = getattr(output, "content", "") or ""
                        tool_calls = getattr(output, "tool_calls", []) or []
                        src_agent = metadata.get("lc_agent_name", "")
                        if (
                            content
                            and isinstance(content, str)
                            and not tool_calls
                            and src_agent in ("", "research-orchestrator")
                        ):
                            last_ai_content = content

                # ── Tool starts ─────────────────────────────────────
                elif kind == "on_tool_start":
                    inputs = event["data"].get("input", {}) or {}

                    # Clear streamed answer if orchestrator is calling tools
                    if answer_buffer:
                        answer_buffer = ""
                        yield _sse({"type": "answer_clear"})

                    if name in _SEARCH_TOOLS:
                        category = (
                            name.replace("searxng_", "").replace("_search", "")
                            if name != "searxng_search"
                            else "general"
                        )
                        yield _sse({
                            "type": "source",
                            "action": "search",
                            "query": inputs.get("query", ""),
                            "category": category,
                            "agent": agent_name or current_agent,
                        })
                    elif name == "fetch_webpage":
                        url = inputs.get("url", "")
                        if url and url not in sources_collected:
                            sources_collected.append(url)
                        yield _sse({
                            "type": "source",
                            "action": "fetch",
                            "url": url,
                            "agent": agent_name or current_agent,
                        })
                    elif name == "task":
                        yield _sse({
                            "type": "tool",
                            "name": "delegate",
                            "args": {
                                "subagent": inputs.get("subagent_type", ""),
                                "description": inputs.get("description", ""),
                            },
                        })
                    elif name == "write_todos":
                        # Capture planning/decomposition for the UI
                        todos = inputs.get("todos", [])
                        yield _sse({
                            "type": "plan",
                            "todos": todos if isinstance(todos, list) else [],
                            "agent": agent_name or current_agent,
                        })
                    elif name not in ("", None):
                        # Emit file-write events for visibility
                        if name == "write_file":
                            yield _sse({
                                "type": "file",
                                "action": "write",
                                "path": inputs.get("file_path", inputs.get("path", "")),
                                "agent": agent_name or current_agent,
                            })
                        yield _sse({
                            "type": "tool",
                            "name": name,
                            "args": inputs,
                            "agent": agent_name or current_agent,
                        })

                # ── Subagent task completion ─────────────────────────
                elif kind == "on_tool_end" and name == "task":
                    yield _sse({
                        "type": "subagent",
                        "agent": current_agent,
                        "status": "complete",
                    })

              except Exception as event_err:
                # Log but continue — don't let a single event error kill the stream
                import logging
                logging.warning(f"Stream event error (continuing): {event_err}")
                continue

            # Emit collected sources
            if sources_collected:
                yield _sse({"type": "sources", "urls": sources_collected})

            # Emit the final answer
            if last_ai_content:
                yield _sse({"type": "answer", "content": last_ai_content})
                # Persist assistant answer to session
                add_message(session_id, "assistant", last_ai_content)

        except Exception as e:
            yield _sse({"type": "error", "content": str(e)})
        finally:
            yield _sse({"type": "done"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


# ── Session endpoints ──────────────────────────────────────


@app.get("/api/sessions")
async def api_list_sessions():
    return list_sessions()


@app.get("/api/sessions/{session_id}")
async def api_get_session(session_id: str):
    session = get_session(session_id)
    if not session:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"error": "Session not found"})
    return session


@app.delete("/api/sessions/{session_id}")
async def api_delete_session(session_id: str):
    deleted = delete_session(session_id)
    if not deleted:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"error": "Session not found"})
    return {"deleted": True}


# ── Files endpoints ────────────────────────────────────────


@app.get("/api/sessions/{session_id}/files")
async def api_list_files(session_id: str):
    files = get_session_files(session_id)
    if files is None:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"error": "Session not found"})
    return files


@app.get("/api/sessions/{session_id}/files/{file_path:path}")
async def api_read_file(session_id: str, file_path: str):
    content = read_session_file(session_id, file_path)
    if content is None:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"error": "File not found"})
    return {"path": f"/{file_path}", "content": content}
