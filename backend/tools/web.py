"""Web content fetching with thorough HTML cleaning for LLM consumption."""

import re

import httpx
from bs4 import BeautifulSoup, NavigableString

# Tags that are never useful content
_REMOVE_TAGS = [
    "script", "style", "noscript", "iframe", "svg", "canvas",
    "form", "button", "input", "select", "textarea", "option",
    "dialog", "template", "object", "embed", "applet", "audio", "video",
]

# Class/ID substrings that signal boilerplate (matched case-insensitively)
_BOILERPLATE_RE = re.compile(
    r"cookie|consent|gdpr|banner|popup|modal|overlay|"
    r"sidebar|widget|social|share|comment|disqus|"
    r"newsletter|subscribe|signup|login|"
    r"breadcrumb|pagination|related|recommend|trending|"
    r"ad[-_]|ads[-_]|advert|sponsor|promo|"
    r"search-form|toolbar|skip-link|back-to-top",
    re.IGNORECASE,
)


def _is_boilerplate(tag) -> bool:
    """Check if a tag is likely boilerplate based on class/id."""
    classes = " ".join(tag.get("class", []))
    tag_id = tag.get("id", "") or ""
    return bool(_BOILERPLATE_RE.search(classes) or _BOILERPLATE_RE.search(tag_id))


def _clean_html(soup: BeautifulSoup) -> str:
    """Convert cleaned HTML to structured text suitable for LLM analysis.

    Preserves headings (as markdown ##), lists (as - bullets), and
    paragraph structure while stripping all boilerplate.
    """
    # 1. Remove unwanted tags
    for tag in soup(_REMOVE_TAGS):
        tag.decompose()

    # 2. Remove boilerplate by class/id
    for tag in list(soup.find_all(True)):
        if tag.parent is None:
            continue  # already removed
        if _is_boilerplate(tag):
            tag.decompose()

    # 3. Remove hidden elements
    for tag in list(soup.find_all(attrs={"aria-hidden": "true"})):
        if tag.parent is not None:
            tag.decompose()
    for tag in list(soup.find_all(style=re.compile(r"display\s*:\s*none"))):
        if tag.parent is not None:
            tag.decompose()

    # 4. Remove nav/footer/header/aside (semantic HTML5 elements)
    for tag_name in ["nav", "footer", "header", "aside"]:
        for tag in list(soup.find_all(tag_name)):
            if tag.parent is not None:
                tag.decompose()

    # 5. Build structured text
    parts: list[str] = []

    for element in soup.descendants:
        if isinstance(element, NavigableString):
            continue

        if element.name in (f"h{i}" for i in range(1, 7)):
            level = int(element.name[1])
            text = element.get_text(strip=True)
            if text and len(text) > 2:
                parts.append(f"\n{'#' * level} {text}\n")

        elif element.name == "p":
            text = element.get_text(strip=True)
            if text and len(text) > 15:
                parts.append(text + "\n")

        elif element.name == "li":
            text = element.get_text(strip=True)
            if text and len(text) > 10:
                parts.append(f"- {text}")

        elif element.name in ("blockquote",):
            text = element.get_text(strip=True)
            if text and len(text) > 15:
                parts.append(f"> {text}\n")

        elif element.name in ("td", "th"):
            text = element.get_text(strip=True)
            if text:
                parts.append(f"| {text} ")

        elif element.name == "tr":
            parts.append("\n")

    if not parts:
        # Fallback: plain text extraction
        text = soup.get_text(separator="\n", strip=True)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and len(ln.strip()) > 15]
        return "\n".join(lines)

    raw = "\n".join(parts)

    # 6. Deduplicate and normalize
    lines: list[str] = []
    seen: set[str] = set()
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if line in seen:
            continue
        seen.add(line)
        lines.append(line)

    return "\n".join(lines)


async def fetch_webpage(url: str) -> str:
    """Fetch a webpage and return thoroughly cleaned text for LLM analysis.

    Strips ads, navigation, sidebars, popups, forms, social widgets, and other
    boilerplate. Preserves article structure with markdown-style headings (#),
    list items (-), and block quotes (>).

    Returns up to 8000 characters of cleaned, structured content.
    """
    # Normalize unicode hyphens/dashes to ASCII (LLMs sometimes produce U+2010/U+2011/U+2013)
    url = url.replace('\u2010', '-').replace('\u2011', '-').replace('\u2013', '-').replace('\u2014', '-')
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        async with httpx.AsyncClient(
            follow_redirects=True, verify=False, timeout=20
        ) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
    except httpx.HTTPStatusError as e:
        return f"Error fetching {url}: HTTP {e.response.status_code}"
    except httpx.RequestError as e:
        return f"Error fetching {url}: {type(e).__name__}"

    soup = BeautifulSoup(resp.text, "lxml")

    # Try to find the main content area first
    main = (
        soup.find("article")
        or soup.find("main")
        or soup.find(attrs={"role": "main"})
        or soup.find("div", class_=re.compile(r"(article|post|entry|content)[-_]?(body|text|main)?", re.I))
        or soup.body
        or soup
    )

    content = _clean_html(BeautifulSoup(str(main), "lxml"))

    max_chars = 8_000
    if len(content) > max_chars:
        content = content[:max_chars] + "\n\n[Content truncated]"

    return f"Content from {url}:\n\n{content}"
