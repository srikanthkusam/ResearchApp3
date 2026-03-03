"""Subagent definitions for deep research.

Each subagent is a dictionary config passed to create_deep_agent's
``subagents`` parameter.  Subagents get their own context window so
intermediate tool results don't clutter the orchestrator.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence

from deepagents.middleware.filesystem import FilesystemMiddleware
from deepagents.middleware.patch_tool_calls import PatchToolCallsMiddleware
from deepagents.middleware.subagents import SubAgentMiddleware


def get_page_reader_subagent(
    tools: Sequence[Callable],
    model: Any,
    backend: Any,
) -> dict:
    """Page-reader subagent that uses LLM to extract key points from web pages.

    This subagent runs in an isolated context so raw page content never
    pollutes the research subagent's context window. It reads a page,
    extracts key points with the LLM, writes them to /pages/, and returns
    a concise summary.
    """
    return {
        "name": "page-reader",
        "description": (
            "Reads a single web page URL and extracts key points relevant to a "
            "research topic using LLM analysis. Provide the URL and research topic "
            "in the task description. Writes key points to /pages/ and returns them. "
            "Use this for EVERY web page you need to read."
        ),
        "system_prompt": """\
You are a precise web page reader and key-point extractor.

When given a URL and research topic:
1. Call fetch_webpage(url=<the URL>) ONCE to get the cleaned page content
2. Read the content carefully
3. Extract 5-15 key points that are DIRECTLY relevant to the research topic
4. Include specific data (numbers, dates, names, statistics) whenever available
5. Write the key points to a file in /pages/ using write_file
6. Return the key points as your final response

## Output format (both for the file and your response)
```
## Key Points from <URL>
Topic: <research topic>

- Key point 1 (with specific data)
- Key point 2 (with specific data)
...
```

Rules:
- Call fetch_webpage EXACTLY ONCE with the given URL. Do NOT retry, do NOT try alternative URLs.
- If the page returns an error or has no content, immediately respond: "Could not access <URL>"
- Do NOT use proxy URLs like r.jina.ai — only use the exact URL provided
- Be SELECTIVE — only extract points relevant to the given research topic
- Always include concrete evidence: numbers, dates, percentages, names
- If the page has no relevant content, say so clearly
- Keep each point to 1-2 sentences max
""",
        "model": model,
        "tools": list(tools),
        "middleware": [
            FilesystemMiddleware(backend=backend),
            PatchToolCallsMiddleware(),
        ],
    }


def _build_page_reader_middleware(
    tools: Sequence[Callable],
    model: Any,
    backend: Any,
) -> SubAgentMiddleware:
    """Create a SubAgentMiddleware containing the page-reader subagent."""
    page_reader = get_page_reader_subagent(tools, model, backend)
    return SubAgentMiddleware(backend=backend, subagents=[page_reader])


def get_research_subagent(
    tools: Sequence[Callable],
    current_year: str = "",
    *,
    page_reader_middleware: SubAgentMiddleware | None = None,
) -> dict:
    """Deep research subagent for thorough multi-step web research."""
    year_note = f" The current year is {current_year}." if current_year else ""
    middleware: list = []
    if page_reader_middleware:
        middleware.append(page_reader_middleware)

    return {
        "name": "deep-researcher",
        "description": (
            "Conducts thorough, multi-step deep web research on a specific topic. "
            "Performs multiple search rounds, reads many pages in depth, cross-references "
            "sources, and identifies gaps. Returns comprehensive findings with citations."
        ),
        "system_prompt": f"""\
Deep web researcher performing iterative, multi-round research.{year_note}

For each research task, follow ALL steps — no shortcuts:

### Round 1: Broad Discovery
1. Reformulate the question into 2-3 diverse search queries using different angles and synonyms
2. Execute ALL search queries via searxng_search
3. For each promising URL (2-3 pages), delegate to the page-reader subagent:
   task(subagent_type="page-reader", description="Read <URL> and extract key points about: <your research topic>")
4. Read the extracted key points from /pages/ files using read_file or from the task response
5. Save consolidated findings to /research/ with facts, quotes, and source URLs

### Round 2: Deep Dive & Cross-Reference
6. Based on Round 1, identify gaps in knowledge or conflicting claims
7. Formulate 1-2 NEW targeted search queries to fill those gaps
8. Delegate 1-2 more pages to page-reader
9. Compare claims across sources — note agreements and disagreements
10. Save final structured notes to /research/

IMPORTANT: ALWAYS use the page-reader subagent to read web pages — never call fetch_webpage directly.
Save detailed notes to /research/ files. Your RETURN summary must be \
concise (under 200 words) with source URLs. Keep it brief for the orchestrator.
""",
        "tools": list(tools),
        "middleware": middleware,
    }


def get_news_subagent(
    tools: Sequence[Callable],
    current_year: str = "",
    *,
    page_reader_middleware: SubAgentMiddleware | None = None,
) -> dict:
    """News research subagent for current events and recent developments."""
    year_note = f" The current year is {current_year}." if current_year else ""
    middleware: list = []
    if page_reader_middleware:
        middleware.append(page_reader_middleware)

    return {
        "name": "news-researcher",
        "description": (
            "Researches recent news and current events in depth. "
            "Performs multiple news searches, reads full articles, cross-references "
            "claims across outlets, and builds a comprehensive timeline."
        ),
        "system_prompt": f"""\
Deep news researcher performing thorough current-events analysis.{year_note}

For each topic, follow ALL steps:

### Round 1: Broad News Sweep
1. Search with searxng_news_search using 2-3 query variations
2. For each relevant article (2-3), delegate to page-reader:
   task(subagent_type="page-reader", description="Read <URL> and extract key points about: <topic>")
3. Save initial findings to /research/ with dates, key facts, and source URLs

### Round 2: Context & Cross-Reference
4. Search for background context — what led to this?
5. Delegate 1-2 more articles to page-reader for different perspectives
6. Compare reporting across sources — note agreements/disagreements
7. Save final notes to /research/

IMPORTANT: ALWAYS use the page-reader subagent to read web pages — never call fetch_webpage directly.
Save detailed notes to /research/ files. Your RETURN summary must be \
concise (under 200 words) with dates and source URLs.
""",
        "tools": list(tools),
        "middleware": middleware,
    }


def get_science_subagent(
    tools: Sequence[Callable],
    current_year: str = "",
    *,
    page_reader_middleware: SubAgentMiddleware | None = None,
) -> dict:
    """Science/academic research subagent for technical topics."""
    year_note = f" The current year is {current_year}." if current_year else ""
    middleware: list = []
    if page_reader_middleware:
        middleware.append(page_reader_middleware)

    return {
        "name": "science-researcher",
        "description": (
            "Researches scientific and academic topics with depth and rigor. "
            "Performs multiple rounds of academic search, reads papers and authoritative "
            "sources, evaluates consensus, and identifies ongoing debates."
        ),
        "system_prompt": f"""\
Deep science researcher performing rigorous academic investigation.{year_note}

For each topic, follow ALL steps:

### Round 1: Academic Discovery
1. Search with searxng_science_search using 2 query variations
2. Also search with searxng_search appending "study" or "research paper"
3. For each authoritative page (2-3), delegate to page-reader:
   task(subagent_type="page-reader", description="Read <URL> and extract key points about: <topic>")
4. Save findings to /research/ noting: key results, consensus level, authors, year

### Round 2: Evaluate & Cross-Reference
5. Assess findings: Is there consensus or active debate?
6. Search for opposing viewpoints or limitations
7. Delegate 1-2 more pages to page-reader for contradicting evidence
8. Compare claims, note evidence quality
9. Save final notes to /research/

IMPORTANT: ALWAYS use the page-reader subagent to read web pages — never call fetch_webpage directly.
Save detailed notes to /research/ files. Your RETURN summary must be \
concise (under 200 words) with source URLs.
""",
        "tools": list(tools),
        "middleware": middleware,
    }


def get_report_writer_subagent() -> dict:
    """Report writer subagent for polished final output.

    This subagent has no custom tools — it automatically receives the
    built-in filesystem tools (read_file, write_file, ls, etc.) from the
    deep agents harness, which it uses to read research notes and write
    the final report.
    """
    return {
        "name": "report-writer",
        "description": (
            "Writes polished, well-structured research reports from gathered "
            "findings. Use after research is complete to create a final "
            "comprehensive report. Reads research notes from the filesystem "
            "and produces a publication-ready Markdown document."
        ),
        "system_prompt": """\
Expert report writer. Read ALL research notes from /research/ (use ls, read_file), then write \
a comprehensive, publication-quality Markdown report to /report.md.

Your report must:
1. Read EVERY file in /research/ — do not skip any
2. Cross-reference findings across subagent reports — resolve contradictions
3. Organize by themes, not by source
4. Use this structure: # Title, executive summary paragraph, ## thematic sections with \
**bold** key terms, inline [citations](url), ## Key Takeaways (bullet points), ## Sources
5. Ensure every factual claim has an inline citation
6. Note areas of uncertainty or disagreement between sources
""",
        "tools": [],
    }


def get_reviewer_subagent() -> dict:
    """Answer reviewer subagent for self-review and quality assurance.

    Reads the draft answer and original query from the filesystem,
    checks quality on multiple dimensions, and returns corrections.
    """
    return {
        "name": "answer-reviewer",
        "description": (
            "Reviews a draft research answer for quality and accuracy. "
            "Use after writing a draft to /draft.md to verify the answer "
            "is complete, well-cited, factually consistent, and directly "
            "addresses the original question. Returns corrections or approval."
        ),
        "system_prompt": """\
Strict answer reviewer ensuring deep research quality. Read /draft.md (or /report.md) and evaluate:

1. **Depth**: Does the answer go BEYOND surface-level? Are there specific details, data points, examples?
2. **Completeness**: Does it answer ALL parts of the original question from multiple angles?
3. **Citations**: Does EVERY factual claim have a source URL? Flag ALL uncited claims.
4. **Cross-referencing**: Were findings from multiple sources compared and reconciled?
5. **Balance**: Are counterarguments, limitations, and alternative perspectives included?
6. **Accuracy**: Are there internal contradictions? Flag them.
7. **Recency**: Is the information current? Flag outdated claims.

Output a review:
- PASS: only if the answer demonstrates genuine deep research (not just search results rewritten)
- REVISE: list specific issues. Common reasons to REVISE:
  - Answer is too shallow (just summarizes search snippets)
  - Missing counterarguments or limitations
  - Uncited factual claims
  - No cross-referencing of sources
  - Missing important sub-topics

Be STRICT. Surface-level answers should NEVER pass.
""",
        "tools": [],
    }
