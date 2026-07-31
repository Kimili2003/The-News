import asyncio
import json
import threading
import time
from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from urllib.request import Request
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.time import as_utc, utc_now
from app.db.base import Base
from app.models import (
    Claim,
    ClaimStatus,
    ClaimType,
    DataOrigin,
    Event,
    EventItem,
    EventStatus,
    Evidence,
    EvidenceLevel,
    IngestionMethod,
    QueryPlan,
    RawItem,
    RawItemReviewStatus,
    Source,
    SourcePlan,
    SourceRegistry,
    SourceType,
    SupportType,
    TopicRun,
    TopicRunClaim,
    TopicRunEvent,
    TopicRunRawItem,
    TopicRunStatus,
    TosRiskLevel,
)
from app.services.extraction import llm_provider
from app.services.ingestion import discovery_dispatcher
from app.services.ingestion import http as ingestion_http
from app.services.ingestion.http import (
    UnsafeOutboundURLError,
    ingestion_user_agent,
    validate_outbound_url,
)
from app.services.ingestion.types import ConnectorResult, FetchedItem
from app.services.topic_intelligence import topic_run_service
from app.services.topic_intelligence.topic_graphrag_orchestrator import (
    answer_topic_question,
)
from app.services.topic_intelligence.topic_run_audit_logger import set_progress
from app.services.topic_intelligence.topic_schemas import TopicRunCreateRequest


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    Base.metadata.create_all(engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


def test_progress_elapsed_time_is_scoped_to_the_current_phase():
    old_phase_start = datetime.now(UTC) - timedelta(seconds=12)
    topic_run = SimpleNamespace(
        topic_metadata={
            "progress": {
                "phase": "crawl",
                "phaseStartedAt": old_phase_start.isoformat(),
            }
        }
    )

    crawl_progress = set_progress(
        topic_run,
        phase="crawl",
        stage="fetching",
        percent=50,
        message="Collecting",
    )
    analysis_progress = set_progress(
        topic_run,
        phase="analyze",
        stage="extracting",
        percent=5,
        message="Analyzing",
    )

    assert crawl_progress["elapsedSeconds"] >= 11
    assert analysis_progress["elapsedSeconds"] < 1
    assert analysis_progress["phaseStartedAt"] != crawl_progress["phaseStartedAt"]


def test_utc_helpers_return_aware_values_and_normalize_sqlite_datetimes():
    current = utc_now()
    normalized_naive = as_utc(datetime(2026, 1, 2, 3, 4, 5))
    normalized_offset = as_utc(datetime.fromisoformat("2026-01-02T04:04:05+01:00"))

    assert current.tzinfo is UTC
    assert normalized_naive.isoformat() == "2026-01-02T03:04:05+00:00"
    assert normalized_offset == normalized_naive


def test_cors_origins_are_explicit_normalized_and_deduplicated(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://EXAMPLE.com/, http://localhost:3000, https://example.com",
    )

    assert Settings().cors_origins == [
        "https://example.com",
        "http://localhost:3000",
    ]


@pytest.mark.parametrize(
    "origins",
    [
        "*",
        "ftp://example.com",
        "https://example.com/path",
        "https://user:secret@example.com",
        "https://example.com?debug=true",
        "https://example.com:not-a-port",
        "https://",
    ],
)
def test_cors_origins_reject_wildcards_and_non_origins(monkeypatch, origins):
    monkeypatch.setenv("CORS_ORIGINS", origins)

    with pytest.raises(ValueError, match="CORS_ORIGINS|Invalid CORS"):
        Settings()


def test_startup_recovery_fails_interrupted_work_but_preserves_ready_crawl(db):
    interrupted = TopicRun(
        topic="interrupted analysis",
        normalized_topic="interrupted analysis",
        language="en",
        status=TopicRunStatus.extracting,
        topic_metadata={
            "ephemeral": False,
            "warnings": [],
            "progress": {
                "phase": "analyze",
                "stage": "extraction",
                "percent": 35,
            },
        },
    )
    crawl_ready = TopicRun(
        topic="ready crawl",
        normalized_topic="ready crawl",
        language="en",
        status=TopicRunStatus.ingesting,
        raw_items_count=1,
        topic_metadata={
            "ephemeral": False,
            "stages": [{"stage": "crawl", "status": "succeeded"}],
            "progress": {
                "phase": "crawl",
                "stage": "complete",
                "percent": 100,
            },
        },
    )
    db.add_all([interrupted, crawl_ready])
    db.commit()

    recovered = topic_run_service.recover_interrupted_topic_runs(db)

    db.refresh(interrupted)
    db.refresh(crawl_ready)
    assert recovered == 1
    assert interrupted.status == TopicRunStatus.failed
    assert interrupted.finished_at is not None
    assert "backend restart" in interrupted.error_message
    assert interrupted.topic_metadata["progress"]["stage"] == "interrupted"
    assert interrupted.topic_metadata["stages"][-1]["stage"] == "recovery"
    assert crawl_ready.status == TopicRunStatus.ingesting
    assert crawl_ready.error_message is None


def test_expired_ephemeral_cleanup_is_bounded_and_preserves_saved_runs(db):
    old = datetime.now(UTC) - timedelta(hours=48)
    expired = TopicRun(
        topic="expired",
        normalized_topic="expired",
        language="en",
        status=TopicRunStatus.completed,
        topic_metadata={"ephemeral": True},
        updated_at=old,
    )
    saved = TopicRun(
        topic="saved",
        normalized_topic="saved",
        language="en",
        status=TopicRunStatus.completed,
        topic_metadata={"ephemeral": False},
        updated_at=old,
    )
    recent = TopicRun(
        topic="recent",
        normalized_topic="recent",
        language="en",
        status=TopicRunStatus.completed,
        topic_metadata={"ephemeral": True},
    )
    db.add_all([expired, saved, recent])
    db.commit()
    expired_id, saved_id, recent_id = expired.id, saved.id, recent.id

    deleted = topic_run_service.cleanup_expired_ephemeral_topic_runs(
        db,
        ttl_hours=24,
        limit=1,
    )

    assert deleted == 1
    assert db.get(TopicRun, expired_id) is None
    assert db.get(TopicRun, saved_id) is not None
    assert db.get(TopicRun, recent_id) is not None


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/data",
        "http://localhost/admin",
        "http://127.0.0.1:8000/health",
        "http://[::1]/",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.1/private",
    ],
)
def test_outbound_url_guard_rejects_unsafe_targets(url):
    with pytest.raises(UnsafeOutboundURLError):
        validate_outbound_url(url)


def test_outbound_url_guard_rejects_hostname_resolving_private(
    monkeypatch,
):
    monkeypatch.setattr(
        "app.services.ingestion.http.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("192.168.1.8", 443)),
        ],
    )
    with pytest.raises(UnsafeOutboundURLError):
        validate_outbound_url("https://attacker.example/feed")


def test_outbound_url_guard_validates_redirect_destination():
    handler = ingestion_http._SafeRedirectHandler()
    request = Request("https://public.example/feed")
    with pytest.raises(UnsafeOutboundURLError):
        handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "http://127.0.0.1/internal",
        )


def test_cross_origin_redirect_strips_credentials_and_custom_secret_headers(
    monkeypatch,
):
    monkeypatch.setattr(
        ingestion_http,
        "validate_outbound_url",
        lambda url: url,
    )
    request = Request(
        "https://api.example.test/search",
        headers={
            "Accept": "application/json",
            "Authorization": "Bearer secret",
            "Cookie": "session=secret",
            "Proxy-Authorization": "Basic secret",
            "x-api-key": "secret",
        },
    )

    redirected = ingestion_http._SafeRedirectHandler().redirect_request(
        request,
        None,
        302,
        "Found",
        {},
        "https://other.example.test/result",
    )

    assert redirected is not None
    assert {name.lower(): value for name, value in redirected.header_items()} == {"accept": "application/json"}


def test_redirect_blocks_https_downgrade_and_cross_origin_post(monkeypatch):
    monkeypatch.setattr(
        ingestion_http,
        "validate_outbound_url",
        lambda url: url,
    )
    handler = ingestion_http._SafeRedirectHandler()
    with pytest.raises(UnsafeOutboundURLError):
        handler.redirect_request(
            Request("https://api.example.test/search"),
            None,
            302,
            "Found",
            {},
            "http://api.example.test/result",
        )
    with pytest.raises(UnsafeOutboundURLError):
        handler.redirect_request(
            Request(
                "https://api.example.test/token",
                data=b"grant_type=client_credentials",
                method="POST",
            ),
            None,
            307,
            "Temporary Redirect",
            {},
            "https://other.example.test/token",
        )


def test_connected_peer_guard_rejects_rebinding_to_private_address():
    class Socket:
        def __init__(self, address):
            self.address = address
            self.closed = False

        def getpeername(self):
            return (self.address, 443)

        def close(self):
            self.closed = True

    private_socket = Socket("127.0.0.1")
    with pytest.raises(UnsafeOutboundURLError):
        ingestion_http._validate_connected_peer(private_socket)
    assert private_socket.closed is True

    public_socket = Socket("93.184.216.34")
    ingestion_http._validate_connected_peer(public_socket)
    assert public_socket.closed is False


def test_outbound_user_agent_is_configurable_without_placeholder_identity(
    monkeypatch,
):
    monkeypatch.setenv("INGESTION_USER_AGENT", "MyResearchBot/2.0")
    assert ingestion_user_agent() == "MyResearchBot/2.0"
    monkeypatch.delenv("INGESTION_USER_AGENT")
    default = ingestion_user_agent()
    assert default == "THENEWS/0.1 (+https://github.com/Kimili2003/The-News)"


def test_https_peer_handler_is_compatible_with_current_stdlib(monkeypatch):
    handler = ingestion_http._PeerValidatingHTTPSHandler(context=ingestion_http._SSL_CONTEXT)
    captured: dict = {}

    def fake_do_open(connection_class, request, **kwargs):
        captured.update(kwargs)
        return "opened"

    monkeypatch.setattr(handler, "do_open", fake_do_open)
    result = handler.https_open(Request("https://public.example/resource"))

    assert result == "opened"
    assert captured["context"] is ingestion_http._SSL_CONTEXT


def test_ingestion_response_body_is_bounded():
    class Response:
        def __init__(self):
            self.body = b"12345"

        def read(self, amount):
            chunk, self.body = self.body[:amount], self.body[amount:]
            return chunk

        def __exit__(self, *args):
            return None

    response = ingestion_http._BoundedResponse(Response(), max_bytes=4)
    with pytest.raises(ingestion_http.IngestionResponseTooLargeError):
        response.read()


def test_ingestion_response_readline_is_bounded():
    class Response:
        def __init__(self):
            self.body = bytearray(b"12345\n")

        def readline(self, amount):
            count = min(amount, len(self.body))
            chunk = bytes(self.body[:count])
            del self.body[:count]
            return chunk

    response = ingestion_http._BoundedResponse(Response(), max_bytes=4)
    with pytest.raises(ingestion_http.IngestionResponseTooLargeError):
        response.readline()


def test_readline_eof_probe_obeys_expired_deadline():
    class Response:
        calls = 0

        def readline(self, amount):
            self.calls += 1
            return b""

    raw_response = Response()
    response = ingestion_http._BoundedResponse(
        raw_response,
        max_bytes=4,
        deadline=time.monotonic() - 1,
    )
    response._bytes_read = 4

    with pytest.raises(TimeoutError):
        response.readline()
    assert raw_response.calls == 0


def test_response_socket_timeout_uses_only_remaining_deadline(monkeypatch):
    clock = {"now": 100.0}

    class Socket:
        timeout = None

        def settimeout(self, timeout):
            self.timeout = timeout

    socket = Socket()
    raw_response = SimpleNamespace(
        fp=SimpleNamespace(
            raw=SimpleNamespace(
                _sock=socket,
            )
        )
    )
    response = ingestion_http._BoundedResponse(
        raw_response,
        deadline=100.025,
    )
    monkeypatch.setattr(
        ingestion_http.time,
        "monotonic",
        lambda: clock["now"],
    )

    response._set_socket_deadline()
    assert socket.timeout == pytest.approx(0.025)


def test_open_url_uses_one_deadline_for_connection_and_body(monkeypatch):
    clock = {"now": 100.0}

    class Response:
        def __init__(self):
            self.read_calls = 0
            self.closed = False

        def read(self, amount):
            self.read_calls += 1
            clock["now"] += 0.05
            return b"ok"

        def close(self):
            self.closed = True

    raw_response = Response()

    class Opener:
        timeout = None

        def open(self, request, timeout):
            self.timeout = timeout
            clock["now"] += 0.06
            return raw_response

    opener = Opener()
    monkeypatch.setattr(ingestion_http, "_OPENER", opener)
    monkeypatch.setattr(
        ingestion_http,
        "validate_outbound_url",
        lambda url: url,
    )
    monkeypatch.setattr(
        ingestion_http.time,
        "monotonic",
        lambda: clock["now"],
    )

    response = ingestion_http.open_url(
        "https://public.example.test/search",
        timeout=0.1,
    )
    assert opener.timeout == pytest.approx(0.1)

    with response:
        with pytest.raises(TimeoutError):
            response.read()
    assert raw_response.read_calls == 1
    assert raw_response.closed is True


def test_open_url_closes_response_when_connection_exhausts_deadline(monkeypatch):
    clock = {"now": 100.0}

    class Response:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    raw_response = Response()

    class Opener:
        def open(self, request, timeout):
            clock["now"] += 0.11
            return raw_response

    monkeypatch.setattr(ingestion_http, "_OPENER", Opener())
    monkeypatch.setattr(
        ingestion_http,
        "validate_outbound_url",
        lambda url: url,
    )
    monkeypatch.setattr(
        ingestion_http.time,
        "monotonic",
        lambda: clock["now"],
    )

    with pytest.raises(TimeoutError):
        ingestion_http.open_url(
            "https://public.example.test/search",
            timeout=0.1,
        )
    assert raw_response.closed is True


def test_requested_hosted_llm_does_not_silently_fall_back(monkeypatch):
    llm_provider.reset_default_provider()
    monkeypatch.setattr(
        llm_provider,
        "get_settings",
        lambda: SimpleNamespace(
            llm_provider="openai",
            llm_model=None,
            openai_api_key=None,
            anthropic_api_key=None,
        ),
    )
    with pytest.raises(llm_provider.LLMProviderUnavailable):
        llm_provider.get_default_provider()
    llm_provider.reset_default_provider()


def test_hosted_llm_uses_bounded_timeout_and_retry_configuration(monkeypatch):
    from app.services.extraction import api_llm_provider

    captured: dict = {}

    class FakeOpenAIProvider:
        provider_name = "openai"
        model_name = "test-model"

        def __init__(self, **kwargs):
            captured.update(kwargs)

    llm_provider.reset_default_provider()
    monkeypatch.setattr(
        llm_provider,
        "get_settings",
        lambda: SimpleNamespace(
            llm_provider="openai",
            llm_model="test-model",
            openai_api_key="test-key",
            anthropic_api_key=None,
            llm_request_timeout_seconds=30,
            llm_max_retries=1,
        ),
    )
    monkeypatch.setattr(
        api_llm_provider,
        "OpenAILLMProvider",
        FakeOpenAIProvider,
    )

    provider = llm_provider.get_default_provider()

    assert provider.provider_name == "openai"
    assert captured == {
        "api_key": "test-key",
        "model": "test-model",
        "timeout_seconds": 30,
        "max_retries": 1,
    }
    llm_provider.reset_default_provider()


def test_discovery_registry_policy_is_tightened_for_existing_rows(db):
    source = Source(
        name="[DISCOVERY] Google News",
        url="https://discovery.local/news",
        source_type=SourceType.news,
        reliability_score=90,
    )
    db.add(source)
    db.flush()
    db.add(
        SourceRegistry(
            source_id=source.id,
            source_type=SourceType.news,
            evidence_level=EvidenceLevel.independent_report,
            reliability_prior=90,
            can_confirm_facts=True,
            can_generate_signals=True,
            requires_corroboration=False,
            ingestion_method=IngestionMethod.rss,
            tos_risk_level=TosRiskLevel.low,
        )
    )
    db.commit()

    updated = discovery_dispatcher._ensure_source(
        db,
        discovery_dispatcher.CATEGORIES["news"],
    )
    assert updated.registry.can_confirm_facts is False
    assert updated.registry.requires_corroboration is True
    assert int(updated.registry.reliability_prior) == 40
    assert updated.registry.max_claim_status_allowed == ClaimStatus.supported
    assert updated.registry.confirmation_scope == "reported_claims_only"
    assert updated.registry.domain_expertise == [
        "news",
        "current_events",
        "reported_claims",
    ]
    assert updated.domain_expertise == updated.registry.domain_expertise


def test_discovery_category_policy_fields_are_complete_and_consistent(db):
    for spec in discovery_dispatcher.CATEGORIES.values():
        source = discovery_dispatcher._ensure_source(db, spec)
        registry = source.registry
        assert registry.max_claim_status_allowed == spec.max_claim_status_allowed
        assert registry.confirmation_scope == spec.confirmation_scope
        assert registry.domain_expertise == list(spec.domain_expertise)
        assert source.domain_expertise == list(spec.domain_expertise)
        assert 1 <= spec.max_queries <= discovery_dispatcher.DISCOVERY_MAX_QUERIES_PER_CATEGORY
        if spec.can_confirm_facts:
            assert registry.max_claim_status_allowed == ClaimStatus.confirmed
            assert registry.confirmation_scope not in {
                "none",
                "signal_only",
                "reported_claims_only",
            }
        else:
            assert registry.max_claim_status_allowed != ClaimStatus.confirmed


def test_discovery_does_not_fetch_or_write_when_real_ingestion_is_disabled(
    monkeypatch,
):
    class NoDatabaseAccess:
        def query(self, *args, **kwargs):
            raise AssertionError("database must not be touched")

    monkeypatch.setattr(
        discovery_dispatcher,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=False),
    )
    result = discovery_dispatcher.discover_for_topic_run(
        NoDatabaseAccess(),
        topic_run=SimpleNamespace(id=uuid4()),
        categories=["news"],
        queries=["topic"],
    )
    assert result["write_blocked"] is True
    assert result["items_created"] == 0


def test_discovery_fetches_in_parallel_and_keeps_persistence_on_caller_thread(
    monkeypatch,
):
    caller_thread = threading.get_ident()
    active = 0
    max_active = 0
    lock = threading.Lock()
    persisted_on: list[int] = []

    def fetch(query, *, limit):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.04)
        with lock:
            active -= 1
        return ConnectorResult(
            items=[
                FetchedItem(
                    url=f"https://public.example/{query}",
                    title=f"Result {query}",
                )
            ]
        )

    spec = SimpleNamespace(source_name="parallel", fetch=fetch)
    monkeypatch.setattr(
        discovery_dispatcher,
        "CATEGORIES",
        {"parallel": spec},
    )
    monkeypatch.setattr(
        discovery_dispatcher,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=True),
    )
    monkeypatch.setattr(
        discovery_dispatcher,
        "_ensure_source",
        lambda db, source_spec: SimpleNamespace(id=uuid4(), name="parallel"),
    )

    def persist(db, **kwargs):
        persisted_on.append(threading.get_ident())
        return discovery_dispatcher.PersistOutcome(
            raw_created=True,
            binding_created=True,
        )

    monkeypatch.setattr(discovery_dispatcher, "_persist_item", persist)
    fake_db = SimpleNamespace(
        flush=lambda: None,
        begin_nested=lambda: nullcontext(),
    )
    result = discovery_dispatcher.discover_for_topic_run(
        fake_db,
        topic_run=SimpleNamespace(id=uuid4()),
        categories=["parallel"],
        queries=["one", "two", "three"],
        time_budget_seconds=1,
    )
    assert result["tasks_completed"] == 3
    assert max_active > 1
    assert persisted_on == [caller_thread, caller_thread, caller_thread]


def test_discovery_respects_each_category_query_cap(db, monkeypatch):
    calls: list[tuple[str, str]] = []

    def fetch_for(category):
        def fetch(query, *, limit):
            calls.append((category, query))
            return ConnectorResult(items=[])

        return fetch

    categories = {
        "news": replace(
            discovery_dispatcher.CATEGORIES["news"],
            fetch=fetch_for("news"),
        ),
        "academic": replace(
            discovery_dispatcher.CATEGORIES["academic"],
            fetch=fetch_for("academic"),
        ),
    }
    monkeypatch.setattr(discovery_dispatcher, "CATEGORIES", categories)
    monkeypatch.setattr(
        discovery_dispatcher,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=True),
    )
    run = TopicRun(
        topic="query caps",
        normalized_topic="query caps",
        language="en",
        status=TopicRunStatus.planning,
        topic_metadata={"filters": {}},
    )
    db.add(run)
    db.flush()

    result = discovery_dispatcher.discover_for_topic_run(
        db,
        topic_run=run,
        categories=list(categories),
        queries=["one", "two", "three"],
        time_budget_seconds=1,
    )

    assert calls.count(("news", "one")) == 1
    assert calls.count(("news", "two")) == 1
    assert not any(category == "news" and query == "three" for category, query in calls)
    assert calls.count(("academic", "one")) == 1
    assert not any(category == "academic" and query != "one" for category, query in calls)
    assert result["tasks_total"] == 3
    assert result["queries_by_category"] == {
        "news": ["one", "two"],
        "academic": ["one"],
    }


def test_discovery_observations_are_bounded_on_run_binding(db, monkeypatch):
    monkeypatch.setattr(
        discovery_dispatcher,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=True),
    )
    source = discovery_dispatcher._ensure_source(
        db,
        discovery_dispatcher.CATEGORIES["news"],
    )
    run = TopicRun(
        topic="binding metadata",
        normalized_topic="binding metadata",
        language="en",
        status=TopicRunStatus.planning,
        topic_metadata={"filters": {}},
    )
    db.add(run)
    db.flush()
    item = FetchedItem(
        url="https://public.example/story",
        title="Bounded discovery metadata",
        snippet="A stable source result.",
        metadata={"discovery": "test_provider", "publisher": "Test Publisher"},
    )

    for index in range(discovery_dispatcher.DISCOVERY_MAX_OBSERVATIONS_PER_BINDING + 4):
        with db.begin_nested():
            discovery_dispatcher._persist_item(
                db,
                topic_run=run,
                source=source,
                category="news",
                query=f"query-{index}",
                item=item,
            )

    binding = db.query(TopicRunRawItem).filter(TopicRunRawItem.topic_run_id == run.id).one()
    metadata = binding.discovery_metadata
    assert binding.discovery_query == "query-0"
    assert len(metadata["observations"]) == (discovery_dispatcher.DISCOVERY_MAX_OBSERVATIONS_PER_BINDING)
    assert metadata["observationCount"] == (discovery_dispatcher.DISCOVERY_MAX_OBSERVATIONS_PER_BINDING + 4)
    assert metadata["observationsTruncated"] is True
    assert metadata["ephemeral"] is True
    assert metadata["observations"][0] == {
        "category": "news",
        "query": "query-0",
        "connectorSourceId": str(source.id),
        "provider": "test_provider",
    }
    raw_metadata = binding.raw_item.ingestion_metadata or {}
    assert "discoveryCategory" not in raw_metadata
    assert "discoveryQuery" not in raw_metadata
    assert "discoveryObservations" not in raw_metadata
    assert "ephemeral" not in raw_metadata
    assert not hasattr(discovery_dispatcher, "_BIND_IN_FLIGHT")


def test_discovery_savepoint_isolates_malformed_item(db, monkeypatch):
    def fetch(query, *, limit):
        return ConnectorResult(
            items=[
                FetchedItem(
                    url="https://public.example/malformed",
                    title="Malformed author",
                    author=123,  # type: ignore[arg-type]
                ),
                FetchedItem(
                    url="https://public.example/valid",
                    title="Valid result survives",
                    author="Researcher",
                ),
            ]
        )

    categories = {
        "news": replace(
            discovery_dispatcher.CATEGORIES["news"],
            fetch=fetch,
            max_queries=1,
        )
    }
    monkeypatch.setattr(discovery_dispatcher, "CATEGORIES", categories)
    monkeypatch.setattr(
        discovery_dispatcher,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=True),
    )
    run = TopicRun(
        topic="savepoint isolation",
        normalized_topic="savepoint isolation",
        language="en",
        status=TopicRunStatus.planning,
        topic_metadata={"filters": {}},
    )
    db.add(run)
    db.flush()

    result = discovery_dispatcher.discover_for_topic_run(
        db,
        topic_run=run,
        categories=["news"],
        queries=["one"],
        time_budget_seconds=1,
    )

    assert result["item_error_count"] == 1
    assert result["item_error_details"][0]["errorType"] == "TypeError"
    assert result["items_created"] == 1
    assert db.query(TopicRunRawItem).filter_by(topic_run_id=run.id).count() == 1
    assert db.query(RawItem).filter_by(title="Valid result survives").count() == 1
    assert db.query(RawItem).filter_by(title="Malformed author").count() == 0


def test_discovery_savepoint_counts_conflict_and_continues(monkeypatch):
    items = [
        FetchedItem(
            url="https://public.example/conflict",
            title="Conflicting result",
        ),
        FetchedItem(
            url="https://public.example/survivor",
            title="Surviving result",
        ),
    ]

    def fetch(query, *, limit):
        return ConnectorResult(items=items)

    categories = {
        "news": replace(
            discovery_dispatcher.CATEGORIES["news"],
            fetch=fetch,
            max_queries=1,
        )
    }
    monkeypatch.setattr(discovery_dispatcher, "CATEGORIES", categories)
    monkeypatch.setattr(
        discovery_dispatcher,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=True),
    )
    monkeypatch.setattr(
        discovery_dispatcher,
        "_ensure_source",
        lambda db, source_spec: SimpleNamespace(id=uuid4(), name="news"),
    )
    persisted_titles: list[str] = []

    def persist(db, **kwargs):
        item = kwargs["item"]
        if item.title == "Conflicting result":
            raise IntegrityError("INSERT", {}, RuntimeError("duplicate"))
        persisted_titles.append(item.title)
        return discovery_dispatcher.PersistOutcome(
            raw_created=True,
            binding_created=True,
        )

    monkeypatch.setattr(discovery_dispatcher, "_persist_item", persist)
    savepoint_count = 0

    def begin_nested():
        nonlocal savepoint_count
        savepoint_count += 1
        return nullcontext()

    result = discovery_dispatcher.discover_for_topic_run(
        SimpleNamespace(flush=lambda: None, begin_nested=begin_nested),
        topic_run=SimpleNamespace(id=uuid4()),
        categories=["news"],
        queries=["one"],
        time_budget_seconds=1,
    )

    assert savepoint_count == 2
    assert result["item_error_count"] == 1
    assert result["item_error_details"] == [
        {
            "source": discovery_dispatcher.CATEGORIES["news"].source_name,
            "query": "one",
            "errorType": "IntegrityError",
        }
    ]
    assert result["items_created"] == 1
    assert persisted_titles == ["Surviving result"]


def test_discovery_total_budget_does_not_wait_for_slow_worker(monkeypatch):
    def slow_fetch(query, *, limit):
        time.sleep(0.25)
        return ConnectorResult(items=[])

    monkeypatch.setattr(
        discovery_dispatcher,
        "CATEGORIES",
        {"slow": SimpleNamespace(source_name="slow", fetch=slow_fetch)},
    )
    monkeypatch.setattr(
        discovery_dispatcher,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=True),
    )
    monkeypatch.setattr(
        discovery_dispatcher,
        "_ensure_source",
        lambda db, source_spec: SimpleNamespace(id=uuid4(), name="slow"),
    )
    started = time.monotonic()
    result = discovery_dispatcher.discover_for_topic_run(
        SimpleNamespace(flush=lambda: None),
        topic_run=SimpleNamespace(id=uuid4()),
        categories=["slow"],
        queries=["one"],
        time_budget_seconds=0.02,
    )
    assert time.monotonic() - started < 0.15
    assert result["tasks_completed"] == 0
    assert "time budget exceeded" in result["skipped"][0]["reason"]


def test_empty_source_allowlist_does_not_bind_matching_global_raw_item(db):
    source = Source(
        name="Policy blocked",
        url="https://public.example/feed",
        source_type=SourceType.news,
        reliability_score=20,
    )
    db.add(source)
    db.flush()
    raw = RawItem(
        source_id=source.id,
        url="https://public.example/topic",
        title="Boundaries in topic policy",
        raw_hash=str(uuid4()),
        source_type=SourceType.news,
        review_status=RawItemReviewStatus.reviewed,
        data_origin=DataOrigin.real_ingestion,
    )
    run = TopicRun(
        topic="topic policy",
        normalized_topic="topic policy",
        language="en",
        status=TopicRunStatus.planning,
        topic_metadata={"filters": {}},
    )
    db.add_all([raw, run])
    db.flush()
    query_plan = QueryPlan(
        topic_run_id=run.id,
        original_query=run.topic,
        normalized_query=run.normalized_topic,
        expanded_queries=["topic policy"],
        language_variants=["topic policy"],
        entity_hints=[],
    )
    source_plan = SourcePlan(
        topic_run_id=run.id,
        allowed_source_ids=[],
        blocked_source_ids=[str(source.id)],
        source_types=[],
        policy_reasons={},
    )
    db.add_all([query_plan, source_plan])
    db.flush()
    run.query_plan_id = query_plan.id
    run.source_plan_id = source_plan.id
    db.commit()

    topic_run_service._bind_topic_records(db, run)
    assert db.query(TopicRunRawItem).filter(TopicRunRawItem.topic_run_id == run.id).count() == 0


def test_topic_binding_requires_raw_item_lineage_not_global_text_match(db):
    source = Source(
        name="Scoped source",
        url="https://public.example/feed",
        source_type=SourceType.news,
        reliability_score=50,
    )
    db.add(source)
    db.flush()
    bound_raw = RawItem(
        source_id=source.id,
        url="https://public.example/bound",
        title="Bound source material",
        raw_hash=str(uuid4()),
        source_type=SourceType.news,
        review_status=RawItemReviewStatus.reviewed,
        data_origin=DataOrigin.real_ingestion,
    )
    unrelated_raw = RawItem(
        source_id=source.id,
        url="https://public.example/unrelated",
        title="GraphRAG evidence provenance",
        raw_hash=str(uuid4()),
        source_type=SourceType.news,
        review_status=RawItemReviewStatus.reviewed,
        data_origin=DataOrigin.real_ingestion,
    )
    run = TopicRun(
        topic="GraphRAG evidence provenance",
        normalized_topic="graphrag evidence provenance",
        language="en",
        status=TopicRunStatus.ingesting,
        topic_metadata={"filters": {}},
    )
    db.add_all([bound_raw, unrelated_raw, run])
    db.flush()
    query_plan = QueryPlan(
        topic_run_id=run.id,
        original_query=run.topic,
        normalized_query=run.normalized_topic,
        expanded_queries=[run.normalized_topic],
        language_variants=[run.normalized_topic],
        entity_hints=[],
    )
    source_plan = SourcePlan(
        topic_run_id=run.id,
        allowed_source_ids=[],
        blocked_source_ids=[],
        source_types=[],
        policy_reasons={},
    )
    db.add_all([query_plan, source_plan])
    db.flush()
    run.query_plan_id = query_plan.id
    run.source_plan_id = source_plan.id
    db.add(
        TopicRunRawItem(
            topic_run_id=run.id,
            raw_item_id=bound_raw.id,
            source_id=source.id,
            relevance_score=80,
        )
    )
    event = Event(
        title="GraphRAG evidence provenance",
        summary="Text matches, but lineage belongs to another RawItem.",
        category="research",
        status=EventStatus.reported,
        data_origin=DataOrigin.real_extraction,
    )
    db.add(event)
    db.flush()
    db.add(EventItem(event_id=event.id, raw_item_id=unrelated_raw.id))
    claim = Claim(
        event_id=event.id,
        text="GraphRAG evidence provenance is globally matched.",
        claim_type=ClaimType.reported_claim,
        status=ClaimStatus.supported,
        data_origin=DataOrigin.review_approved,
    )
    db.add(claim)
    db.flush()
    db.add(
        Evidence(
            claim_id=claim.id,
            source_id=source.id,
            raw_item_id=unrelated_raw.id,
            evidence_text="Unrelated evidence",
            support_type=SupportType.supports,
            data_origin=DataOrigin.review_approved,
        )
    )
    db.commit()

    topic_run_service._bind_topic_records(db, run)

    assert db.query(TopicRunClaim).filter(TopicRunClaim.topic_run_id == run.id).count() == 0
    assert db.query(TopicRunEvent).filter(TopicRunEvent.topic_run_id == run.id).count() == 0


def test_failed_crawl_retry_reuses_unique_plans_and_reports_progress(
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        topic_run_service,
        "get_settings",
        lambda: SimpleNamespace(real_ingestion_enabled=False),
    )
    created = topic_run_service.create_topic_run(
        db,
        TopicRunCreateRequest(topic="retryable topic", sourceCategories=[]),
    )
    run_id = created["topicRun"]["id"]

    first = topic_run_service.crawl_topic_run(db, run_id)["topicRun"]
    assert first["metadata"]["progress"]["percent"] == 100
    run = db.get(TopicRun, run_id)
    run.status = TopicRunStatus.failed
    run.error_message = "simulated transient failure"
    db.commit()

    second = topic_run_service.crawl_topic_run(db, run_id)["topicRun"]
    assert second["metadata"]["progress"]["stage"] == "complete"
    assert db.query(QueryPlan).filter(QueryPlan.topic_run_id == run_id).count() == 1
    assert db.query(SourcePlan).filter(SourcePlan.topic_run_id == run_id).count() == 1


def test_topic_graphrag_ranks_claims_by_question():
    report = SimpleNamespace(
        executive_summary="General topic summary.",
        confirmed_findings=[
            {
                "claimId": "battery-claim",
                "text": "The robot battery lasts twelve hours.",
                "citations": [
                    {
                        "claimId": "battery-claim",
                        "evidenceId": "battery-evidence",
                    }
                ],
            },
            {
                "claimId": "camera-claim",
                "text": "The robot camera supports depth sensing.",
                "citations": [
                    {
                        "claimId": "camera-claim",
                        "evidenceId": "camera-evidence",
                    }
                ],
            },
        ],
        reported_claims=[],
        community_signals=[],
        disputed_points=[],
        citations=[
            {"claimId": "battery-claim", "evidenceId": "battery-evidence"},
            {"claimId": "camera-claim", "evidenceId": "camera-evidence"},
        ],
        limitations=[],
    )
    graph = SimpleNamespace(
        nodes_json=[
            {"id": "claim:battery-claim"},
            {"id": "evidence:battery-evidence"},
            {"id": "claim:camera-claim"},
            {"id": "evidence:camera-evidence"},
        ],
        edges_json=[
            {
                "id": "battery-edge",
                "type": "claim_supported_by_evidence",
                "source": "claim:battery-claim",
                "target": "evidence:battery-evidence",
            },
            {
                "id": "camera-edge",
                "type": "claim_supported_by_evidence",
                "source": "claim:camera-claim",
                "target": "evidence:camera-evidence",
            },
        ],
    )
    run = SimpleNamespace(id=uuid4(), report=report, graph_view=graph)

    battery = answer_topic_question(run, "How long does the battery last?")
    assert "twelve hours" in battery["answer"]
    assert battery["citations"] == [{"claimId": "battery-claim", "evidenceId": "battery-evidence"}]
    assert battery["graphPaths"][0]["edges"] == ["battery-edge"]

    unrelated = answer_topic_question(run, "What is the tax rate?")
    assert unrelated["status"] == "insufficient_evidence"
    assert unrelated["citations"] == []


def test_legacy_topic_report_does_not_bypass_question_relevance():
    report = SimpleNamespace(
        executive_summary="A broad summary that is unrelated to arbitrary questions.",
        confirmed_findings=[],
        reported_claims=[],
        community_signals=[],
        disputed_points=[],
        citations=[{"evidenceId": "legacy-evidence"}],
        limitations=[],
    )
    run = SimpleNamespace(
        id=uuid4(),
        report=report,
        graph_view=SimpleNamespace(nodes_json=[], edges_json=[]),
    )

    result = answer_topic_question(run, "What is the unrelated tax rate?")
    assert result["status"] == "insufficient_evidence"
    assert result["citations"] == []
    assert result["retrieval"]["mode"] == "legacy_report_unscoped"


def test_pipeline_failure_message_does_not_persist_internal_details(db):
    run = TopicRun(
        topic="safe failure",
        normalized_topic="safe failure",
        language="en",
        status=TopicRunStatus.planning,
        topic_metadata={"filters": {}},
    )
    db.add(run)
    db.commit()

    topic_run_service._record_pipeline_failure(
        db,
        run.id,
        phase="crawl",
        exc=RuntimeError("postgresql://private-host/customer-secret"),
    )
    db.refresh(run)
    assert "private-host" not in (run.error_message or "")
    assert run.error_message == "Pipeline failed. Check backend logs for the internal error."


def test_background_runner_records_failure_and_releases_started_guard(
    monkeypatch,
):
    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    run_key = f"{run_id}:crawl"
    recorded = threading.Event()
    fake_db = SimpleNamespace(close=lambda: None)

    monkeypatch.setattr(topic_runs_stream, "SessionLocal", lambda: fake_db)
    monkeypatch.setattr(
        topic_runs_stream.topic_run_service,
        "crawl_topic_run",
        lambda db, topic_run_id: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    def record_failure(db, topic_run_id, *, phase, exc):
        assert phase == "crawl"
        assert str(exc) == "boom"
        recorded.set()

    monkeypatch.setattr(
        topic_runs_stream.topic_run_service,
        "_record_pipeline_failure",
        record_failure,
    )
    with topic_runs_stream._started_lock:
        topic_runs_stream._started_runs.add(run_key)
    topic_runs_stream._kick_off_background(run_id, "crawl")

    assert recorded.wait(timeout=1)
    deadline = time.monotonic() + 1
    while run_key in topic_runs_stream._started_runs and time.monotonic() < deadline:
        time.sleep(0.005)
    assert run_key not in topic_runs_stream._started_runs


def test_background_runner_does_not_record_http_conflict_as_failure(
    monkeypatch,
):
    from fastapi import HTTPException

    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    run_key = f"{run_id}:crawl"
    fake_db = SimpleNamespace(close=lambda: None)
    failure_calls: list[Exception] = []

    monkeypatch.setattr(topic_runs_stream, "SessionLocal", lambda: fake_db)
    monkeypatch.setattr(
        topic_runs_stream.topic_run_service,
        "crawl_topic_run",
        lambda db, topic_run_id: (_ for _ in ()).throw(HTTPException(status_code=409, detail="already running")),
    )
    monkeypatch.setattr(
        topic_runs_stream.topic_run_service,
        "_record_pipeline_failure",
        lambda db, topic_run_id, *, phase, exc: failure_calls.append(exc),
    )
    with topic_runs_stream._started_lock:
        topic_runs_stream._started_runs.add(run_key)

    topic_runs_stream._kick_off_background(run_id, "crawl")

    deadline = time.monotonic() + 1
    while run_key in topic_runs_stream._started_runs and time.monotonic() < deadline:
        time.sleep(0.005)
    assert run_key not in topic_runs_stream._started_runs
    assert failure_calls == []


def test_background_worker_pool_is_bounded_and_restartable():
    from app.api.routes import topic_runs_stream

    topic_runs_stream.shutdown_background_tasks()
    try:
        topic_runs_stream.startup_background_tasks()
        first = topic_runs_stream._executor
        topic_runs_stream.startup_background_tasks()

        assert topic_runs_stream._executor is first
        assert first is not None
        assert first._max_workers == topic_runs_stream.BACKGROUND_WORKERS

        topic_runs_stream.shutdown_background_tasks()
        assert topic_runs_stream._executor is None

        topic_runs_stream.startup_background_tasks()
        assert topic_runs_stream._executor is not first
    finally:
        topic_runs_stream.shutdown_background_tasks()


def test_discovery_worker_pool_is_bounded_and_restartable():
    discovery_dispatcher.shutdown_discovery_executor()
    try:
        discovery_dispatcher.startup_discovery_executor()
        first = discovery_dispatcher._DISCOVERY_EXECUTOR
        discovery_dispatcher.startup_discovery_executor()

        assert discovery_dispatcher._DISCOVERY_EXECUTOR is first
        assert first is not None
        assert first._max_workers == discovery_dispatcher.DISCOVERY_GLOBAL_NETWORK_SLOTS

        discovery_dispatcher.shutdown_discovery_executor()
        assert discovery_dispatcher._DISCOVERY_EXECUTOR is None

        discovery_dispatcher.startup_discovery_executor()
        assert discovery_dispatcher._DISCOVERY_EXECUTOR is not first
    finally:
        discovery_dispatcher.shutdown_discovery_executor()


def test_background_submission_failure_releases_duplicate_guard(monkeypatch):
    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    run_key = f"{run_id}:crawl"
    run = SimpleNamespace(
        status=TopicRunStatus.pending,
        raw_items_count=0,
        topic_metadata={"stages": []},
    )
    monkeypatch.setattr(
        topic_runs_stream.topic_run_service,
        "topic_run_or_404",
        lambda db, topic_run_id: run,
    )
    monkeypatch.setattr(
        topic_runs_stream,
        "_kick_off_background",
        lambda topic_run_id, phase: (_ for _ in ()).throw(RuntimeError("worker pool stopped")),
    )
    with topic_runs_stream._started_lock:
        topic_runs_stream._started_runs.discard(run_key)

    with pytest.raises(HTTPException) as exc_info:
        topic_runs_stream._ensure_started(object(), run_id, "crawl")

    assert exc_info.value.status_code == 503
    with topic_runs_stream._started_lock:
        assert run_key not in topic_runs_stream._started_runs


def test_analyze_stream_start_requires_completed_crawl_with_items(
    monkeypatch,
):
    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    run_key = f"{run_id}:analyze"
    kicked_off: list[tuple[object, str]] = []
    run = SimpleNamespace(
        status=TopicRunStatus.pending,
        raw_items_count=0,
        topic_metadata={"stages": []},
    )
    monkeypatch.setattr(
        topic_runs_stream.topic_run_service,
        "topic_run_or_404",
        lambda db, topic_run_id: run,
    )
    monkeypatch.setattr(
        topic_runs_stream,
        "_kick_off_background",
        lambda topic_run_id, phase: kicked_off.append((topic_run_id, phase)),
    )
    with topic_runs_stream._started_lock:
        topic_runs_stream._started_runs.discard(run_key)

    assert topic_runs_stream._ensure_started(object(), run_id, "analyze") is False

    run.status = TopicRunStatus.ingesting
    run.raw_items_count = 1
    run.topic_metadata = {
        "stages": [{"stage": "crawl", "status": "partial"}],
    }
    assert topic_runs_stream._ensure_started(object(), run_id, "analyze") is False

    run.topic_metadata = {
        "stages": [{"stage": "crawl", "status": "succeeded"}],
    }
    assert topic_runs_stream._ensure_started(object(), run_id, "analyze") is True
    assert kicked_off == [(run_id, "analyze")]

    with topic_runs_stream._started_lock:
        topic_runs_stream._started_runs.discard(run_key)


def test_stream_get_only_validates_and_closes_short_session(monkeypatch):
    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    closed: list[bool] = []
    fake_db = SimpleNamespace(close=lambda: closed.append(True))
    monkeypatch.setattr(topic_runs_stream, "SessionLocal", lambda: fake_db)
    monkeypatch.setattr(
        topic_runs_stream.topic_run_service,
        "topic_run_or_404",
        lambda db, topic_run_id: SimpleNamespace(id=topic_run_id),
    )
    monkeypatch.setattr(
        topic_runs_stream,
        "_ensure_started",
        lambda *args, **kwargs: pytest.fail("GET stream must not start work"),
    )

    response = topic_runs_stream.stream_topic_run(
        run_id,
        phase="crawl",
        restarted=False,
    )

    assert response.media_type == "text/event-stream"
    assert closed == [True]


def test_sse_reconnect_terminal_includes_warnings_and_discovery(monkeypatch):
    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    state = {
        "status": TopicRunStatus.ingesting.value,
        "stages": [
            {
                "stage": "discovery",
                "status": "partial",
                "details": {
                    "items_created": 1,
                    "skipped": [
                        {
                            "source": "news",
                            "reason": "rate limit (429)",
                        }
                    ],
                },
            },
            {"stage": "crawl", "status": "succeeded", "details": {}},
        ],
        "progress": {
            "phase": "crawl",
            "stage": "complete",
            "percent": 100,
            "message": "Collection complete.",
        },
        "counts": {
            "rawItems": 1,
            "claims": 0,
            "evidence": 0,
            "events": 0,
            "graphNodes": 0,
            "graphEdges": 0,
        },
        "errorMessage": None,
        "warnings": ["One source was rate limited."],
    }
    monkeypatch.setattr(topic_runs_stream, "_read_state", lambda topic_run_id: state)
    monkeypatch.setattr(
        topic_runs_stream,
        "_read_new_raw_items",
        lambda topic_run_id, since_count: [],
    )

    async def collect_terminal() -> list[bytes]:
        chunks: list[bytes] = []
        async for chunk in topic_runs_stream._event_stream(
            run_id,
            "crawl",
            restarted=True,
        ):
            chunks.append(chunk)
            if b"event: terminal" in chunk:
                break
        return chunks

    chunks = asyncio.run(collect_terminal())
    assert chunks[0] == b"retry: 1500\n\n"
    terminal = next(chunk for chunk in chunks if b"event: terminal" in chunk)
    payload = json.loads(terminal.decode().split("data: ", 1)[1])
    assert payload["warnings"] == ["One source was rate limited."]
    assert payload["discovery"]["items_created"] == 1


def test_sse_emits_heartbeat_when_state_is_idle(monkeypatch):
    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    state = {
        "status": TopicRunStatus.planning.value,
        "stages": [],
        "progress": None,
        "counts": {
            "rawItems": 0,
            "claims": 0,
            "evidence": 0,
            "events": 0,
            "graphNodes": 0,
            "graphEdges": 0,
        },
        "errorMessage": None,
        "warnings": [],
    }
    monkeypatch.setattr(topic_runs_stream, "_read_state", lambda topic_run_id: state)
    monkeypatch.setattr(
        topic_runs_stream,
        "_read_new_raw_items",
        lambda topic_run_id, since_count: [],
    )
    monkeypatch.setattr(topic_runs_stream, "SSE_HEARTBEAT_SECONDS", 0)

    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(topic_runs_stream.asyncio, "sleep", no_sleep)

    async def collect_heartbeat() -> list[bytes]:
        chunks: list[bytes] = []
        async for chunk in topic_runs_stream._event_stream(run_id, "crawl"):
            chunks.append(chunk)
            if chunk == b": heartbeat\n\n":
                break
        return chunks

    chunks = asyncio.run(collect_heartbeat())
    assert b": heartbeat\n\n" in chunks


def test_analyze_stream_suppresses_stale_crawl_progress(monkeypatch):
    from app.api.routes import topic_runs_stream

    run_id = uuid4()
    counts = {
        "rawItems": 2,
        "claims": 0,
        "evidence": 0,
        "events": 0,
        "graphNodes": 0,
        "graphEdges": 0,
    }
    stale = {
        "status": TopicRunStatus.ingesting.value,
        "stages": [],
        "progress": {
            "phase": "crawl",
            "stage": "complete",
            "percent": 100,
            "message": "Collection complete.",
        },
        "counts": counts,
        "errorMessage": None,
        "warnings": [],
    }
    live = {
        **stale,
        "status": TopicRunStatus.extracting.value,
        "progress": {
            "phase": "analyze",
            "stage": "extraction",
            "percent": 12,
            "message": "Extracting evidence.",
        },
    }
    reads = 0

    def read_state(topic_run_id):
        nonlocal reads
        reads += 1
        return stale if reads <= 2 else live

    monkeypatch.setattr(topic_runs_stream, "_read_state", read_state)
    monkeypatch.setattr(
        topic_runs_stream,
        "_read_new_raw_items",
        lambda topic_run_id, since_count: [],
    )

    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(topic_runs_stream.asyncio, "sleep", no_sleep)

    async def first_progress() -> list[bytes]:
        chunks: list[bytes] = []
        async for chunk in topic_runs_stream._event_stream(run_id, "analyze"):
            chunks.append(chunk)
            if b"event: progress" in chunk:
                break
        return chunks

    chunks = asyncio.run(first_progress())
    progress_chunks = [chunk for chunk in chunks if b"event: progress" in chunk]
    assert len(progress_chunks) == 1
    assert b'"phase": "analyze"' in progress_chunks[0]
    assert b'"phase": "crawl"' not in progress_chunks[0]


def test_phase_claim_is_atomic_and_rejects_duplicate_analysis(db):
    run = TopicRun(
        topic="atomic analysis",
        normalized_topic="atomic analysis",
        language="en",
        status=TopicRunStatus.ingesting,
        topic_metadata={"filters": {}},
    )
    db.add(run)
    db.commit()

    claimed = topic_run_service._claim_phase(
        db,
        run.id,
        eligible_statuses={TopicRunStatus.ingesting},
        claimed_status=TopicRunStatus.extracting,
        error_code="DUPLICATE",
        error_message="already claimed",
    )
    assert claimed.status == TopicRunStatus.extracting

    with pytest.raises(HTTPException) as exc_info:
        topic_run_service._claim_phase(
            db,
            run.id,
            eligible_statuses={TopicRunStatus.ingesting},
            claimed_status=TopicRunStatus.extracting,
            error_code="DUPLICATE",
            error_message="already claimed",
        )
    assert exc_info.value.status_code == 409
    db.refresh(claimed)
    assert claimed.status == TopicRunStatus.extracting


def test_cancel_does_not_overwrite_a_terminal_run(db):
    run = TopicRun(
        topic="finished analysis",
        normalized_topic="finished analysis",
        language="en",
        status=TopicRunStatus.completed,
        topic_metadata={"filters": {}, "warnings": []},
    )
    db.add(run)
    db.commit()

    result = topic_run_service.cancel_topic_run(db, run.id)["topicRun"]
    db.refresh(run)

    assert result["status"] == TopicRunStatus.completed
    assert run.status == TopicRunStatus.completed
    assert run.error_message is None
    assert not (run.topic_metadata or {}).get("cancelRequested")


def test_cancelled_run_cannot_be_implicitly_restarted(db):
    run = TopicRun(
        topic="cancelled analysis",
        normalized_topic="cancelled analysis",
        language="en",
        status=TopicRunStatus.planning,
        topic_metadata={"filters": {}},
    )
    db.add(run)
    db.commit()

    topic_run_service.cancel_topic_run(db, run.id)
    with pytest.raises(HTTPException) as exc_info:
        topic_run_service._claim_phase(
            db,
            run.id,
            eligible_statuses=topic_run_service._CRAWL_ELIGIBLE_STATUSES,
            claimed_status=TopicRunStatus.planning,
            error_code="CANCELLED",
            error_message="cancelled",
        )

    assert exc_info.value.status_code == 409
    db.refresh(run)
    assert run.status == TopicRunStatus.cancelled
    assert run.error_message == "TopicRun was cancelled."


def test_full_pipeline_stops_after_cancellation_even_with_collected_items(
    monkeypatch,
):
    cancelled = {
        "topicRun": {
            "status": TopicRunStatus.cancelled,
            "rawItemsCount": 2,
        }
    }
    monkeypatch.setattr(
        topic_run_service,
        "crawl_topic_run",
        lambda db, topic_run_id: cancelled,
    )
    monkeypatch.setattr(
        topic_run_service,
        "analyze_topic_run",
        lambda db, topic_run_id: pytest.fail("A cancelled crawl must never start analysis."),
    )

    assert topic_run_service.start_topic_run(object(), uuid4()) is cancelled


def test_graph_payload_overrides_stale_topic_node_with_current_run_status():
    graph_view = SimpleNamespace(
        id=uuid4(),
        topic_run_id=uuid4(),
        graph_build_run_id=uuid4(),
        nodes_json=[
            {
                "id": "topic",
                "type": "topic",
                "label": "Evidence graphs",
                "status": TopicRunStatus.building_graph.value,
            },
            {
                "id": "event:1",
                "type": "event",
                "label": "Event",
                "status": "confirmed",
            },
        ],
        edges_json=[],
        layout_json={},
        created_at=utc_now(),
    )

    payload = topic_run_service.graph_payload(
        graph_view,
        topic_run_status=TopicRunStatus.completed.value,
    )

    assert payload["nodes"][0]["status"] == TopicRunStatus.completed.value
    assert payload["nodes"][1]["status"] == "confirmed"
    assert graph_view.nodes_json[0]["status"] == (TopicRunStatus.building_graph.value)


def test_discovery_outcome_reports_empty_and_partial_runs_honestly():
    empty_run = SimpleNamespace(topic_metadata={"warnings": []})
    status = topic_run_service._record_discovery_outcome(
        empty_run,
        {
            "tasks_total": 2,
            "tasks_completed": 2,
            "items_created": 0,
            "skipped": [],
            "errors": [],
        },
    )
    assert status == "partial"
    assert "no eligible results" in empty_run.topic_metadata["warnings"][0]

    partial_run = SimpleNamespace(topic_metadata={"warnings": []})
    status = topic_run_service._record_discovery_outcome(
        partial_run,
        {
            "tasks_total": 2,
            "tasks_completed": 1,
            "items_created": 3,
            "skipped": [{"reason": "discovery time budget exceeded (30s)"}],
            "errors": [],
        },
    )
    assert status == "partial"
    assert "partial results" in partial_run.topic_metadata["warnings"][0]


def test_topic_relevance_requires_multiple_terms_for_longer_queries():
    query = ["C2PA content provenance standard"]

    assert topic_run_service._minimum_topic_match_score(query[0]) == 65
    assert topic_run_service._text_match_score(
        ["Cloudinary provides content services"],
        query,
    )[0] == 55
    assert topic_run_service._text_match_score(
        ["C2PA provides content provenance metadata"],
        query,
    )[0] >= 65
    assert topic_run_service._minimum_topic_match_score("NVIDIA Blackwell") == 65
    assert topic_run_service._minimum_topic_match_score("OpenAI") == 55


def test_topic_relevance_accepts_translation_without_pooling_broad_terms():
    queries = ["具身智能", "embodied intelligence", "content provenance"]

    assert topic_run_service._topic_relevance_match(
        ["New advances in embodied intelligence"],
        queries,
    )[0] == 95
    assert topic_run_service._topic_relevance_match(
        ["Cloudinary provides content services"],
        queries,
    )[0] == 0
