import json
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

from app.models import EvidenceLevel, SourceType
from app.services.ingestion import (
    arxiv_connector,
    github_issues_connector,
    github_search_connector,
    google_news_connector,
    reddit_search_connector,
    semantic_scholar_connector,
    wikipedia_connector,
)
from app.services.ingestion.evidence_role import derive_role
from app.services.ingestion.types import ConnectorResult, FetchedItem


class FakeResponse:
    def __init__(self, payload: dict):
        self.body = json.dumps(payload).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


def test_evidence_role_preserves_explicit_corroboration_policy():
    source = SimpleNamespace(source_type=SourceType.official)
    registry = SimpleNamespace(
        can_confirm_facts=True,
        requires_corroboration=True,
        evidence_level=EvidenceLevel.primary_record,
    )

    role = derive_role(source, registry)

    assert role.code == "primary_confirms"
    assert role.canConfirmFacts is True
    assert role.requiresCorroboration is True


def test_arxiv_connector_enforces_process_wide_start_interval(monkeypatch):
    monotonic_values = iter([10.0, 12.0])
    sleeps: list[float] = []
    monkeypatch.setattr(
        arxiv_connector.time,
        "monotonic",
        lambda: next(monotonic_values),
    )
    monkeypatch.setattr(
        arxiv_connector.time,
        "sleep",
        lambda seconds: sleeps.append(seconds),
    )
    monkeypatch.setattr(arxiv_connector, "_ARXIV_NEXT_START", 12.0)

    body = arxiv_connector._read_rate_limited(
        lambda *args, **kwargs: FakeResponse({}),
        "https://export.arxiv.org/api/query?search_query=test",
        apply_limit=True,
    )

    assert body == b"{}"
    assert sleeps == [2.0]
    assert arxiv_connector._ARXIV_NEXT_START == 15.0


def test_arxiv_connector_uses_a_bounded_request_timeout():
    observed_timeouts: list[float] = []

    def opener(*args, timeout, **kwargs):
        observed_timeouts.append(timeout)
        return FakeResponse({})

    arxiv_connector._read_rate_limited(
        opener,
        "https://export.arxiv.org/api/query?search_query=test",
        apply_limit=False,
    )

    assert observed_timeouts == [arxiv_connector.ARXIV_REQUEST_TIMEOUT_SECONDS]
    assert arxiv_connector.ARXIV_REQUEST_TIMEOUT_SECONDS <= 10


def test_github_search_connectors_encode_plain_queries_as_query_values():
    urls: list[str] = []

    def opener(url, **kwargs):
        urls.append(str(url))
        return FakeResponse({"items": []})

    github_search_connector.fetch("robot safety recall", opener=opener)
    github_issues_connector.fetch("robot safety recall", opener=opener)

    repository_query = parse_qs(urlsplit(urls[0]).query)["q"][0]
    issues_query = parse_qs(urlsplit(urls[1]).query)["q"][0]
    assert repository_query == "robot safety recall"
    assert issues_query == "robot safety recall in:title,body is:issue"


def test_wikipedia_search_returns_plain_text_lead_extracts():
    urls: list[str] = []

    def opener(url, **kwargs):
        urls.append(str(url))
        return FakeResponse(
            {
                "query": {
                    "pages": [
                        {
                            "pageid": 1,
                            "index": 1,
                            "title": "Content Credentials",
                            "fullurl": "https://en.wikipedia.org/wiki/Content_Credentials",
                            "extract": (
                                "Content Credentials are cryptographically signed "
                                "provenance metadata for digital media."
                            ),
                        }
                    ]
                }
            }
        )

    result = wikipedia_connector.fetch("content provenance", opener=opener)
    query = parse_qs(urlsplit(urls[0]).query)

    assert query["generator"] == ["search"]
    assert query["prop"] == ["extracts|info"]
    assert result.items[0].snippet == (
        "Content Credentials are cryptographically signed provenance metadata "
        "for digital media."
    )


def test_google_news_snippets_decode_html_entities():
    assert google_news_connector._strip_html(
        "<a>Evidence search</a>&nbsp;&nbsp;Publisher"
    ) == "Evidence search\u00a0\u00a0Publisher"


def test_semantic_scholar_429_uses_and_caches_openalex_fallback(monkeypatch):
    semantic_scholar_connector._reset_cooldown_for_tests()
    calls = 0

    def rate_limited(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise HTTPError(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            429,
            "Too Many Requests",
            {"Retry-After": "60"},
            None,
        )

    fallback_item = FetchedItem(
        url="https://openalex.org/W1",
        title="Fallback paper",
    )
    monkeypatch.setattr(
        semantic_scholar_connector.openalex_connector,
        "fetch",
        lambda *args, **kwargs: ConnectorResult(items=[fallback_item]),
    )

    first = semantic_scholar_connector.fetch(
        "graph retrieval",
        opener=rate_limited,
    )
    second = semantic_scholar_connector.fetch(
        "graph retrieval",
        opener=rate_limited,
    )

    assert calls == 1
    assert first.items[0].title == "Fallback paper"
    assert second.items[0].title == "Fallback paper"
    assert "cooldown" in (second.message or "").lower()
    semantic_scholar_connector._reset_cooldown_for_tests()


def test_reddit_oauth_token_is_reused_without_putting_secrets_in_urls(
    monkeypatch,
):
    monkeypatch.setenv("REDDIT_CLIENT_ID", "client-id")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "super-secret")
    reddit_search_connector._reset_token_cache_for_tests()
    token_calls = 0
    search_calls = 0
    request_urls: list[str] = []

    def opener(request, **kwargs):
        nonlocal token_calls, search_calls
        assert isinstance(request, Request)
        request_urls.append(request.full_url)
        if request.full_url.endswith("/api/v1/access_token"):
            token_calls += 1
            assert request.get_header("Authorization", "").startswith("Basic ")
            return FakeResponse({"access_token": "oauth-token", "expires_in": 3600})
        search_calls += 1
        assert request.get_header("Authorization") == "Bearer oauth-token"
        return FakeResponse({"data": {"children": []}})

    reddit_search_connector.fetch("evidence graphs", opener=opener)
    reddit_search_connector.fetch("source provenance", opener=opener)

    assert token_calls == 1
    assert search_calls == 2
    assert all("super-secret" not in url for url in request_urls)
    assert all("oauth-token" not in url for url in request_urls)
    reddit_search_connector._reset_token_cache_for_tests()
