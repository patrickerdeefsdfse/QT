from src.rag.web_rag import answer_with_web_rag
from src.rag.web_search import WebSearchResult, search_web, web_results_to_documents


class FakeSearchResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return """
        <html><body>
          <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">
            示例公司公告
          </a>
          <a class="result__snippet">这是一条关于公司公告和风险提示的摘要。</a>
          <a class="result__a" href="https://example.com/b">行业新闻</a>
          <a class="result__snippet">行业新闻摘要，包含同业比较。</a>
        </body></html>
        """.encode("utf-8")


def test_search_web_parses_duckduckgo_html(monkeypatch):
    monkeypatch.setattr("src.rag.web_search.urlopen", lambda request, timeout: FakeSearchResponse())

    results = search_web("公司 公告 风险", max_results=3)

    assert len(results) == 2
    assert results[0].title == "示例公司公告"
    assert results[0].url == "https://example.com/a"
    assert "风险提示" in results[0].snippet


def test_web_results_to_documents_preserves_url():
    documents = web_results_to_documents(
        [WebSearchResult(title="公告", url="https://example.com/notice", snippet="公告摘要")]
    )

    assert documents[0].url == "https://example.com/notice"
    assert documents[0].category == "web_search"


def test_answer_with_web_rag_uses_web_documents(monkeypatch):
    monkeypatch.setattr(
        "src.rag.web_rag.search_web",
        lambda *args, **kwargs: [
            WebSearchResult(
                title="最大回撤资料",
                url="https://example.com/drawdown",
                snippet="最大回撤用于观察策略历史亏损区间。",
                source="test_search",
            )
        ],
    )
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    answer = answer_with_web_rag("最大回撤 风险", prefer_llm=False)

    assert answer.documents
    assert answer.provider == "local+web"
    assert any(document.url == "https://example.com/drawdown" for document in answer.documents)
