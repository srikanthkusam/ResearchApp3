"""Main orchestrator agent for deep research.

Uses the Deep Agents SDK with:
- Subagents for context-isolated research (deep, news, science, report writing)
- A page-reader subagent nested inside research subagents for LLM-based page extraction
- CompositeBackend with long-term memory (StoreBackend at /memories/)
- MemorySaver checkpointer for thread persistence
- InMemoryStore for cross-thread storage
"""

from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, StoreBackend
from deepagents.backends.filesystem import FilesystemBackend
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore

from datetime import datetime, timezone

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

from config import get_settings
from tools import (
    fetch_webpage,
    searxng_news_search,
    searxng_science_search,
    searxng_search,
)

from .subagents import (
    _build_page_reader_middleware,
    get_news_subagent,
    get_report_writer_subagent,
    get_research_subagent,
    get_reviewer_subagent,
    get_science_subagent,
)

ORCHESTRATOR_PROMPT_TEMPLATE = """\
You are a deep research orchestrator. Today's date is {current_date}.
Always use the current year ({current_year}) when searching for recent or latest information.

You perform DEEP RESEARCH — not simple search-and-summarize. This means delegating to \
specialized subagents who conduct multiple rounds of investigation with diverse queries \
and deep page reads.

Follow this pipeline for EVERY query — no shortcuts:

## Step 1: Analyze & Decompose
Classify the query type(s): factual, comparison, how-to, news, scientific, opinion.
Then use `write_todos` to decompose into 2-3 focused sub-questions.
Each todo must be a specific, searchable question mapped to a subagent:
- factual/comparison/how-to → `deep-researcher`
- news/current events → `news-researcher`
- scientific/academic/technical → `science-researcher`
Include at least one sub-question from a DIFFERENT angle (counterarguments, limitations, etc).

## Step 2: Delegate to Subagents
NEVER do simple direct searches yourself. ALWAYS delegate to subagents.
Dispatch ALL sub-questions to the appropriate subagents. Each subagent will perform \
multi-step research with multiple searches and deep page reads.

## Step 3: Synthesize Final Answer
After receiving ALL subagent findings, synthesize a comprehensive Markdown answer yourself.
Cross-reference findings, resolve contradictions, and present a balanced analysis.
Include inline [citations](url) for every key claim.

## Output Format
Markdown with ## headers, bullets, **bold** key terms, inline [citations](url).
End with ## Sources listing all URLs consulted.

## Memory
Check /memories/ first for prior research. Save key findings to /memories/.
"""

# Module-level singletons shared across requests
_store = InMemoryStore()
_checkpointer = MemorySaver()


def _make_backend(runtime):
    """Create a composite backend with filesystem persistence + long-term memory.

    Files written to /pages/ and /research/ are persisted on disk under
    data/{thread_id}/.  The /memories/ route stays on StoreBackend for
    cross-thread persistence.
    """
    config = getattr(runtime, "config", {})
    thread_id = config.get("configurable", {}).get("thread_id", "default")
    thread_dir = DATA_DIR / str(thread_id)
    thread_dir.mkdir(parents=True, exist_ok=True)

    return CompositeBackend(
        default=FilesystemBackend(root_dir=thread_dir, virtual_mode=True),
        routes={"/memories/": StoreBackend(runtime)},
    )


def create_research_agent():
    """Create the main research orchestrator agent with subagents."""
    settings = get_settings()

    now = datetime.now(timezone.utc)
    current_date = now.strftime("%B %d, %Y")
    current_year = str(now.year)
    prompt = ORCHESTRATOR_PROMPT_TEMPLATE.format(
        current_date=current_date,
        current_year=current_year,
    )

    model = ChatOpenAI(
        base_url=settings.llama_cpp_base_url,
        api_key=settings.llama_cpp_api_key,
        model=settings.model_name,
        streaming=True,
        temperature=0.1,
        max_tokens=8192,
    )

    # Each subagent gets only search tools; page reading is delegated
    # to the page-reader subagent via SubAgentMiddleware
    research_tools = [searxng_search]
    news_tools = [searxng_news_search]
    science_tools = [searxng_science_search, searxng_search]

    # Build page-reader middleware (shared by all research subagents)
    page_reader_mw = _build_page_reader_middleware(
        tools=[fetch_webpage],
        model=model,
        backend=_make_backend,
    )

    subagents = [
        get_research_subagent(research_tools, current_year, page_reader_middleware=page_reader_mw),
        get_news_subagent(news_tools, current_year, page_reader_middleware=page_reader_mw),
        get_science_subagent(science_tools, current_year, page_reader_middleware=page_reader_mw),
        get_report_writer_subagent(),
        get_reviewer_subagent(),
    ]

    return create_deep_agent(
        name="research-orchestrator",
        model=model,
        tools=[searxng_search, fetch_webpage],
        system_prompt=prompt,
        subagents=subagents,
        backend=_make_backend,
        store=_store,
        checkpointer=_checkpointer,
    )
