"""SearXNG search tools for web research.

Provides general, news, and science search variants
all backed by a shared SearXNG query helper.
"""

import httpx

from config import get_settings


async def searxng_search(query: str, max_results: int = 5) -> str:
    """Search the web using SearXNG for the given query.
    Returns titles, URLs, and snippets for up to 5 results.
    Use this to find relevant sources on any topic. Call multiple times with different
    query phrasings for thorough research.
    """
    return await _searxng_query(query, max_results=max_results, categories="general")


async def searxng_news_search(query: str, max_results: int = 5) -> str:
    """Search recent news articles using SearXNG.
    Returns titles, URLs, and snippets from up to 5 news sources.
    Use this for recent events, breaking news, and current developments.
    Call multiple times with different query phrasings for thorough coverage.
    """
    return await _searxng_query(query, max_results=max_results, categories="news")


async def searxng_science_search(query: str, max_results: int = 5) -> str:
    """Search scientific and academic content using SearXNG.
    Returns titles, URLs, and snippets from up to 5 academic sources.
    Use this for research papers, scientific topics, and academic content.
    Call multiple times with different query phrasings for comprehensive coverage.
    """
    return await _searxng_query(query, max_results=max_results, categories="science")


async def _searxng_query(
    query: str, max_results: int = 5, categories: str = "general"
) -> str:
    """Internal helper to query SearXNG with specified categories."""
    settings = get_settings()
    try:
        async with httpx.AsyncClient(verify=False, timeout=15) as client:
            resp = await client.get(
                f"{settings.searxng_url.rstrip('/')}/search",
                params={"q": query, "format": "json", "categories": categories},
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPStatusError as e:
        return f"Search error for '{query}': HTTP {e.response.status_code}"
    except httpx.RequestError as e:
        return f"Search error for '{query}': {type(e).__name__}"

    results = data.get("results", [])[:max_results]
    if not results:
        return f"No results found for '{query}' in {categories} category."

    parts = []
    for r in results:
        title = r.get("title", "No title")
        url = r.get("url", "")
        snippet = r.get("content", "")[:200]
        published = r.get("publishedDate", "")
        date_line = f"\nPublished: {published}" if published else ""
        parts.append(f"**{title}**\nURL: {url}\n{snippet}{date_line}")

    return "\n\n---\n\n".join(parts)
