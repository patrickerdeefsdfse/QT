"""Lightweight web search evidence provider for Web RAG."""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from urllib.request import Request, urlopen

from src.rag.schema import RagDocument


DEFAULT_SEARCH_URL = "https://html.duckduckgo.com/html/"


class WebSearchError(RuntimeError):
    """Raised when web search evidence cannot be fetched."""


@dataclass(frozen=True)
class WebSearchResult:
    """One web search result."""

    title: str
    url: str
    snippet: str = ""
    source: str = "duckduckgo_html"


def _clean_url(url: str) -> str:
    """Normalize DuckDuckGo redirect URLs into target URLs."""
    if not url:
        return ""
    candidate = url
    if candidate.startswith("//"):
        candidate = f"https:{candidate}"
    parsed = urlparse(candidate)
    query = parse_qs(parsed.query)
    if "uddg" in query and query["uddg"]:
        return unquote(query["uddg"][0])
    return candidate


class _DuckDuckGoHTMLParser(HTMLParser):
    """Extract titles, URLs, and snippets from DuckDuckGo HTML results."""

    def __init__(self) -> None:
        super().__init__()
        self.results: list[WebSearchResult] = []
        self._in_title = False
        self._in_snippet = False
        self._current_url = ""
        self._title_parts: list[str] = []
        self._snippet_parts: list[str] = []
        self._snippet_result_index: int | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = {key: value or "" for key, value in attrs}
        classes = attrs_map.get("class", "")
        if tag == "a" and "result__a" in classes:
            self._in_title = True
            self._current_url = _clean_url(attrs_map.get("href", ""))
            self._title_parts = []
        elif "result__snippet" in classes:
            self._in_snippet = True
            self._snippet_parts = []
            self._snippet_result_index = len(self.results) - 1 if self.results else None

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self._title_parts.append(text)
        elif self._in_snippet:
            self._snippet_parts.append(text)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title:
            title = " ".join(self._title_parts).strip()
            if title and self._current_url:
                self.results.append(WebSearchResult(title=title, url=self._current_url))
            self._in_title = False
            self._current_url = ""
            self._title_parts = []
        elif self._in_snippet and tag in {"a", "div", "td", "span"}:
            snippet = " ".join(self._snippet_parts).strip()
            if snippet and self._snippet_result_index is not None:
                previous = self.results[self._snippet_result_index]
                self.results[self._snippet_result_index] = WebSearchResult(
                    title=previous.title,
                    url=previous.url,
                    snippet=snippet,
                    source=previous.source,
                )
            self._in_snippet = False
            self._snippet_parts = []
            self._snippet_result_index = None


def search_web(
    query: str,
    *,
    max_results: int = 6,
    domains: list[str] | None = None,
    timeout: float = 12.0,
) -> list[WebSearchResult]:
    """Search the web and return lightweight evidence snippets."""
    cleaned_query = " ".join((query or "").split())
    if not cleaned_query:
        return []
    if domains:
        cleaned_query = f"{cleaned_query} {' '.join(f'site:{domain}' for domain in domains)}"
    url = f"{DEFAULT_SEARCH_URL}?{urlencode({'q': cleaned_query})}"
    request = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36"
            )
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:  # noqa: S310 - public search endpoint.
            html = response.read().decode("utf-8", errors="ignore")
    except HTTPError as exc:
        raise WebSearchError(f"Web search HTTP {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise WebSearchError(f"Web search failed: {exc}") from exc

    parser = _DuckDuckGoHTMLParser()
    parser.feed(html)
    unique: list[WebSearchResult] = []
    seen: set[str] = set()
    for result in parser.results:
        if result.url in seen:
            continue
        seen.add(result.url)
        unique.append(result)
        if len(unique) >= max_results:
            break
    return unique


def web_results_to_documents(results: list[WebSearchResult]) -> list[RagDocument]:
    """Convert web search results into RAG documents."""
    documents: list[RagDocument] = []
    for index, result in enumerate(results, start=1):
        content = result.snippet or result.title
        documents.append(
            RagDocument(
                doc_id=f"web:{index}:{result.url}",
                title=result.title,
                content=content,
                source=result.source,
                category="web_search",
                url=result.url,
                metadata={"url": result.url},
            )
        )
    return documents
