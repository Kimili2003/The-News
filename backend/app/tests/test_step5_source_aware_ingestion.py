import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import get_settings
from app.db.base import Base
from app.main import app
from app.models import (
    ClaimStatus,
    DataOrigin,
    Event,
    EventStatus,
    IngestionMethod,
    RawItem,
    Source,
    SourceRegistry,
    SourceType,
    TosRiskLevel,
)
from app.services.ingestion import (
    arxiv_connector,
    deduplicator,
    github_releases_connector,
    hackernews_connector,
    ingestion_runner,
    normalizer,
    rss_connector,
    sanitizer,
)
from app.services.ingestion.source_policy_guard import evaluate_source_for_ingestion
from app.services.ingestion.types import ConnectorResult, FetchedItem


class FakeResponse:
    def __init__(self, body: bytes):
        self.body = body

    def read(self) -> bytes:
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(engine)


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def add_source(
    db: Session,
    *,
    name: str,
    source_type: SourceType,
    url: str = "https://example.invalid/feed",
    ingestion_method: IngestionMethod | None = IngestionMethod.rss,
    tos_risk_level: TosRiskLevel = TosRiskLevel.low,
    can_confirm: bool = False,
    can_signal: bool = True,
) -> Source:
    source = Source(name=name, url=url, source_type=source_type, reliability_score=60, domain_expertise=["AI"])
    db.add(source)
    db.flush()
    if ingestion_method is not None:
        db.add(
            SourceRegistry(
                source_id=source.id,
                source_type=source.source_type,
                evidence_level="secondary_report",
                domain_expertise=["AI"],
                reliability_prior=60,
                can_confirm_facts=can_confirm,
                can_generate_signals=can_signal,
                requires_corroboration=True,
                max_claim_status_allowed=ClaimStatus.supported if can_confirm else ClaimStatus.unverified,
                confirmation_scope="reported_claims_only",
                ingestion_method=ingestion_method,
                tos_risk_level=tos_risk_level,
            )
        )
        db.flush()
    return source


def test_source_policy_guard_skips_missing_registry_and_prohibited(db_session):
    missing_registry = add_source(db_session, name="Missing Registry", source_type=SourceType.news, ingestion_method=None)
    prohibited = add_source(
        db_session,
        name="Prohibited",
        source_type=SourceType.news,
        tos_risk_level=TosRiskLevel.prohibited,
    )

    missing_decision = evaluate_source_for_ingestion(missing_registry)
    prohibited_decision = evaluate_source_for_ingestion(prohibited)

    assert missing_decision.allowed is False
    assert missing_decision.reason == "source_registry_missing"
    assert prohibited_decision.allowed is False
    assert prohibited_decision.reason == "tos_risk_prohibited"


def test_source_policy_guard_community_signal_allowed_but_cannot_confirm(db_session):
    forum = add_source(
        db_session,
        name="HN",
        source_type=SourceType.forum,
        url="https://hacker-news.firebaseio.com/v0/topstories.json",
        ingestion_method=IngestionMethod.api,
        can_confirm=True,
        can_signal=True,
    )

    decision = evaluate_source_for_ingestion(forum)

    assert decision.allowed is True
    assert decision.can_generate_signal is True
    assert decision.can_confirm_facts is False


def test_source_policy_guard_official_requires_fetchable_ingestion_method(db_session):
    official = add_source(
        db_session,
        name="Official Manual",
        source_type=SourceType.official,
        ingestion_method=IngestionMethod.manual,
        can_confirm=True,
        can_signal=False,
    )

    decision = evaluate_source_for_ingestion(official)

    assert decision.allowed is False
    assert decision.reason == "ingestion_method_not_fetchable"


def test_connectors_parse_mocked_responses():
    rss_body = b"""<rss><channel><item><title>RSS title</title><link>https://item.test/a</link><description>RSS body</description><pubDate>Thu, 04 Jun 2026 12:00:00 GMT</pubDate></item></channel></rss>"""
    github_body = json.dumps(
        [
            {
                "name": "v1",
                "tag_name": "v1.0",
                "html_url": "https://github.test/release",
                "body": "Release body",
                "published_at": "2026-06-04T12:00:00Z",
            }
        ]
    ).encode()
    arxiv_body = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/1234</id><title>Paper title</title><summary>Paper summary</summary><published>2026-06-04T12:00:00Z</published><author><name>Ada</name></author></entry></feed>"""
    hn_ids = json.dumps([123]).encode()
    hn_item = json.dumps({"id": 123, "title": "HN title", "url": "https://hn.item", "by": "user", "time": 1780574400}).encode()

    def opener_for(body: bytes):
        return lambda *args, **kwargs: FakeResponse(body)

    def hn_opener(url, *args, **kwargs):
        return FakeResponse(hn_item if "item/123" in str(url) else hn_ids)

    assert rss_connector.fetch("https://feed.test/rss", opener=opener_for(rss_body)).items[0].title == "RSS title"
    assert github_releases_connector.fetch("https://github.com/o/r", opener=opener_for(github_body)).items[0].title == "v1"
    assert arxiv_connector.fetch("https://export.arxiv.org/api/query", opener=opener_for(arxiv_body)).items[0].author == "Ada"
    assert (
        hackernews_connector.fetch("https://hacker-news.firebaseio.com/v0/topstories.json", opener=hn_opener).items[0].title == "HN title"
    )


def test_registered_source_connector_selection_requires_a_matching_provider():
    openalex = Source(
        name="OpenAlex",
        url="https://api.openalex.org/works",
        source_type=SourceType.academic,
    )
    generic_forum = Source(
        name="Generic forum",
        url="https://forum.example.invalid/api",
        source_type=SourceType.forum,
    )
    arxiv = Source(
        name="arXiv",
        url="https://export.arxiv.org/api/query",
        source_type=SourceType.academic,
    )

    assert ingestion_runner._connector_for(openalex)[1] == "unsupported_connector"
    assert ingestion_runner._connector_for(generic_forum)[1] == "unsupported_connector"
    assert ingestion_runner._connector_for(arxiv)[1] == "arxiv"


def test_normalization_and_dedup_preserve_provenance_without_double_insert(db_session):
    source = add_source(db_session, name="News", source_type=SourceType.news)
    item = FetchedItem(url="https://example.invalid/story?utm_source=x", title="A model ships", text="Body", snippet="Body")

    raw_item, inserted, reason = normalizer.normalize_and_store(db_session, source=source, item=item)
    db_session.commit()
    duplicate, duplicate_inserted, duplicate_reason = normalizer.normalize_and_store(db_session, source=source, item=item)

    assert inserted is True
    assert reason is None
    assert duplicate_inserted is False
    assert duplicate_reason == "exact_duplicate"
    assert duplicate.id == raw_item.id
    assert raw_item.source_id == source.id
    assert raw_item.source_type == SourceType.news
    assert raw_item.raw_hash
    assert raw_item.content_hash
    assert raw_item.canonical_url == "https://example.invalid/story"


def test_exact_dedup_never_collapses_independent_source_provenance(db_session):
    first_source = add_source(
        db_session,
        name="Publisher One",
        source_type=SourceType.news,
    )
    second_source = add_source(
        db_session,
        name="Publisher Two",
        source_type=SourceType.news,
    )
    item = FetchedItem(
        url="https://example.invalid/syndicated-story",
        title="A syndicated report",
        text="Identical body",
        snippet="Identical body",
    )

    first, first_created, _ = normalizer.normalize_and_store(
        db_session,
        source=first_source,
        item=item,
    )
    db_session.commit()
    second, second_created, _ = normalizer.normalize_and_store(
        db_session,
        source=second_source,
        item=item,
    )

    assert first_created is True
    assert second_created is True
    assert second.id != first.id
    assert second.source_id == second_source.id


def test_same_url_with_changed_content_creates_a_fresh_snapshot(db_session):
    source = add_source(
        db_session,
        name="Changing Publisher",
        source_type=SourceType.news,
    )
    first, _, _ = normalizer.normalize_and_store(
        db_session,
        source=source,
        item=FetchedItem(
            url="https://example.invalid/live-story",
            title="Initial headline",
            text="Initial body",
        ),
    )
    db_session.commit()
    second, created, reason = normalizer.normalize_and_store(
        db_session,
        source=source,
        item=FetchedItem(
            url="https://example.invalid/live-story",
            title="Updated headline",
            text="Updated body",
        ),
    )

    assert created is True
    assert reason is None
    assert second.id != first.id
    assert second.title == "Updated headline"


def test_duplicate_window_accepts_mixed_naive_and_aware_utc_datetimes():
    naive = datetime(2026, 7, 30, 12, 0, 0)
    aware = datetime(2026, 7, 30, 12, 0, 1, tzinfo=timezone.utc)
    assert deduplicator._within_window(naive, aware, timedelta(seconds=2))


def test_dedup_finds_similar_title_candidate(db_session):
    source = add_source(db_session, name="News", source_type=SourceType.news)
    first = FetchedItem(
        url="https://example.invalid/story-a",
        title="Robotics lab releases new benchmark",
        text="One",
        published_at=datetime(2026, 6, 1, 12, 0, 0),
    )
    second = FetchedItem(
        url="https://example.invalid/story-b",
        title="Robotics lab releases a new benchmark",
        text="Two",
        published_at=datetime(2026, 6, 2, 12, 0, 0),
    )
    normalizer.normalize_and_store(db_session, source=source, item=first)
    db_session.commit()

    candidates = deduplicator.find_duplicate_candidates(
        db_session,
        title=second.title,
        canonical_url=deduplicator.canonicalize_url(second.url),
        raw_hash="different",
        source_id=source.id,
        reference_time=second.published_at,
    )

    assert candidates[0]["reason"] == "similar_title"


def test_dedup_does_not_flag_similar_title_from_other_source_or_old_window(db_session):
    source = add_source(db_session, name="News", source_type=SourceType.news)
    other_source = add_source(db_session, name="Other News", source_type=SourceType.news)
    old_item = FetchedItem(
        url="https://example.invalid/old-story",
        title="Robotics lab releases new benchmark",
        text="Old",
        published_at=datetime(2026, 1, 1, 12, 0, 0),
    )
    other_source_item = FetchedItem(
        url="https://other.example.invalid/story",
        title="Robotics lab releases new benchmark",
        text="Other",
        published_at=datetime(2026, 6, 2, 12, 0, 0),
    )
    incoming = FetchedItem(
        url="https://example.invalid/new-story",
        title="Robotics lab releases a new benchmark",
        text="New",
        published_at=datetime(2026, 6, 2, 12, 0, 0),
    )
    normalizer.normalize_and_store(db_session, source=source, item=old_item)
    normalizer.normalize_and_store(db_session, source=other_source, item=other_source_item)
    db_session.commit()

    candidates = deduplicator.find_duplicate_candidates(
        db_session,
        title=incoming.title,
        canonical_url=deduplicator.canonicalize_url(incoming.url),
        raw_hash="different",
        source_id=source.id,
        reference_time=incoming.published_at,
    )

    assert candidates == []


def test_pipeline_run_logs_counts_skips_failures_and_duplicates(db_session, monkeypatch):
    monkeypatch.setenv("REAL_INGESTION_ENABLED", "true")
    get_settings.cache_clear()
    add_source(db_session, name="Allowed RSS", source_type=SourceType.news, url="https://feed.test/rss")
    add_source(db_session, name="Missing Registry", source_type=SourceType.news, url="https://feed.test/missing", ingestion_method=None)
    add_source(
        db_session,
        name="Prohibited",
        source_type=SourceType.news,
        url="https://feed.test/prohibited",
        tos_risk_level=TosRiskLevel.prohibited,
    )
    add_source(db_session, name="Failing RSS", source_type=SourceType.news, url="https://feed.test/fail")
    db_session.commit()

    def fake_rss(url: str, *, limit: int = 10):
        if "fail" in url:
            raise RuntimeError("feed unavailable; token=connector-secret; Authorization: Bearer connector-bearer-secret")
        item = FetchedItem(url="https://item.test/a", title="Item A", text="Body")
        return ConnectorResult(items=[item, item])

    monkeypatch.setattr(rss_connector, "fetch", fake_rss)

    result = ingestion_runner.run_fetch_sources(db_session, limit_per_source=5)["pipelineRun"]

    assert result.source_count == 4
    assert result.fetched_count == 2
    assert result.inserted_count == 1
    assert result.duplicate_count == 1
    assert result.skipped_count == 2
    assert result.failed_count == 1
    assert result.status == "partial"
    messages = {step.message for step in result.steps}
    assert "source_registry_missing" in messages
    assert "tos_risk_prohibited" in messages
    assert "connector_failed:RuntimeError" in messages
    serialized_steps = json.dumps([{"message": step.message, "details": step.details} for step in result.steps])
    assert "connector-secret" not in serialized_steps
    assert "connector-bearer-secret" not in serialized_steps


def test_real_mode_default_fetch_scope_excludes_dev_seed_sources(db_session, monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("REAL_INGESTION_ENABLED", "true")
    get_settings.cache_clear()
    add_source(db_session, name="[DEV SEED] Allowed RSS", source_type=SourceType.news, url="https://feed.test/dev")
    add_source(db_session, name="Allowed RSS", source_type=SourceType.news, url="https://feed.test/real")
    db_session.commit()

    seen_urls = []

    def fake_rss(url: str, *, limit: int = 10):
        seen_urls.append(url)
        return ConnectorResult(items=[FetchedItem(url=f"{url}/item", title="Real item", text="Body")])

    monkeypatch.setattr(rss_connector, "fetch", fake_rss)

    result = ingestion_runner.run_fetch_sources(db_session, limit_per_source=5)["pipelineRun"]

    assert result.source_count == 1
    assert result.inserted_count == 1
    assert seen_urls == ["https://feed.test/real"]


def test_pipeline_run_logs_malformed_items_without_crashing(db_session, monkeypatch):
    monkeypatch.setenv("REAL_INGESTION_ENABLED", "true")
    get_settings.cache_clear()
    add_source(db_session, name="Allowed RSS", source_type=SourceType.news, url="https://feed.test/rss")
    db_session.commit()

    def fake_rss(url: str, *, limit: int = 10):
        good = FetchedItem(url="https://item.test/good", title="Good item", text="Body")
        malformed = FetchedItem(url="", title="", text="Missing required fields")
        return ConnectorResult(items=[good, malformed])

    monkeypatch.setattr(rss_connector, "fetch", fake_rss)

    result = ingestion_runner.run_fetch_sources(db_session, limit_per_source=5)["pipelineRun"]

    assert result.fetched_count == 2
    assert result.inserted_count == 1
    assert result.failed_count == 1
    assert result.status == "partial"
    failed_steps = [step for step in result.steps if step.step_name == "normalize" and step.status == "failed"]
    assert failed_steps
    assert failed_steps[0].message == "malformed_fetched_item_missing_url"


def test_pipeline_logs_redact_connector_errors_and_invalid_item_urls(
    db_session,
    monkeypatch,
):
    monkeypatch.setenv("REAL_INGESTION_ENABLED", "true")
    get_settings.cache_clear()
    add_source(
        db_session,
        name="Allowed RSS",
        source_type=SourceType.news,
        url="https://feed.test/rss",
    )
    db_session.commit()

    leaked_url = "https://alice:password123@item.test/story?article=42&api_key=super-secret#access_token=fragment-secret"

    def fake_rss(url: str, *, limit: int = 10):
        return ConnectorResult(
            items=[
                FetchedItem(
                    url=leaked_url,
                    title="Malformed credential URL",
                    text="Body",
                )
            ]
        )

    monkeypatch.setattr(rss_connector, "fetch", fake_rss)

    result = ingestion_runner.run_fetch_sources(
        db_session,
        limit_per_source=5,
    )["pipelineRun"]

    failed_step = next(step for step in result.steps if step.step_name == "normalize" and step.status == "failed")
    serialized = json.dumps({"message": failed_step.message, "details": failed_step.details})
    assert failed_step.message == "malformed_fetched_item_unsafe_url"
    assert failed_step.details["itemUrl"].startswith("https://item.test/story?")
    assert "alice" not in serialized
    assert "password123" not in serialized
    assert "super-secret" not in serialized
    assert "fragment-secret" not in serialized
    assert "%5BREDACTED%5D" in failed_step.details["itemUrl"]


def test_normalizer_removes_sensitive_url_parameters_before_persistence(
    db_session,
):
    source = add_source(
        db_session,
        name="Allowed RSS",
        source_type=SourceType.news,
        url="https://feed.test/rss",
    )
    item = FetchedItem(
        url=("https://item.test/story?id=42&api_key=super-secret&X-Amz-Signature=signed-secret#access_token=fragment-secret"),
        title="Safe stored URL",
        text="Body",
    )

    stored, inserted, _ = normalizer.normalize_and_store(
        db_session,
        source=source,
        item=item,
    )

    assert inserted is True
    assert stored.url == "https://item.test/story?id=42"
    assert stored.canonical_url == "https://item.test/story?id=42"
    assert "secret" not in stored.url


def test_ingestion_sanitizer_preserves_location_without_credentials():
    diagnostic = sanitizer.sanitize_url_for_diagnostics("https://user:pass@example.test/path?page=2&token=secret#access_token=fragment")

    assert diagnostic == ("https://example.test/path?page=%5BREDACTED%5D&token=%5BREDACTED%5D")
    message = sanitizer.sanitize_diagnostic_message("upstream rejected Authorization: Basic dXNlcjpwYXNzd29yZA==")
    assert message == "upstream rejected Authorization: [REDACTED]"


def test_admin_raw_item_api_and_fetch_sources_job(client, db_session, monkeypatch):
    monkeypatch.setenv("REAL_INGESTION_ENABLED", "true")
    get_settings.cache_clear()
    source = add_source(db_session, name="Allowed RSS", source_type=SourceType.news, url="https://feed.test/rss")
    event = Event(
        title="Existing event",
        summary="Existing",
        status=EventStatus.reported,
        importance_score=0,
        confidence_score=0,
        signal_score=0,
    )
    db_session.add(event)
    db_session.commit()

    monkeypatch.setattr(
        rss_connector,
        "fetch",
        lambda url, *, limit=10: ConnectorResult(items=[FetchedItem(url="https://item.test/a", title="Admin item", text="Body")]),
    )

    job_response = client.post("/api/admin/jobs/fetch-sources", json={"sourceIds": [str(source.id)], "limitPerSource": 1})
    assert job_response.status_code == 200
    run_id = job_response.json()["pipelineRun"]["id"]
    assert job_response.json()["pipelineRun"]["insertedCount"] == 1
    assert client.get(f"/api/admin/jobs/{run_id}").status_code == 200
    assert client.get("/api/admin/pipeline-runs").json()["total"] == 1

    raw_items = client.get("/api/admin/raw-items").json()["items"]
    raw_item_id = raw_items[0]["id"]
    assert raw_items[0]["source"]["sourceType"] == "news"
    assert raw_items[0]["dataOrigin"] == "real_ingestion"
    assert raw_items[0]["adminMetadata"]["dataOrigin"] == "real_ingestion"

    patch_response = client.patch(f"/api/admin/raw-items/{raw_item_id}", json={"reviewStatus": "reviewed", "reviewNotes": "Looks relevant"})
    assert patch_response.status_code == 200
    assert patch_response.json()["rawItem"]["reviewStatus"] == "reviewed"

    attach_response = client.post(
        f"/api/admin/raw-items/{raw_item_id}/attach-to-event", json={"eventId": str(event.id), "relevanceScore": 75}
    )
    assert attach_response.status_code == 200
    assert attach_response.json()["eventId"] == str(event.id)

    candidate_response = client.post(f"/api/admin/raw-items/{raw_item_id}/create-event-candidate", json={"category": "ai"})
    assert candidate_response.status_code == 201
    assert candidate_response.json()["status"] == "reported"

    duplicates_response = client.get(f"/api/admin/raw-items/{raw_item_id}/duplicates")
    assert duplicates_response.status_code == 200
    assert duplicates_response.json()["rawItemId"] == raw_item_id

    ignore_response = client.post(f"/api/admin/raw-items/{raw_item_id}/ignore")
    assert ignore_response.status_code == 200
    assert ignore_response.json()["rawItem"]["reviewStatus"] == "ignored"


def test_real_ingestion_write_guard_blocks_without_flag(client, db_session, monkeypatch):
    monkeypatch.delenv("REAL_INGESTION_ENABLED", raising=False)
    get_settings.cache_clear()
    source = add_source(db_session, name="Allowed RSS", source_type=SourceType.news, url="https://feed.test/rss")
    db_session.commit()
    monkeypatch.setattr(
        rss_connector,
        "fetch",
        lambda url, *, limit=10: ConnectorResult(items=[FetchedItem(url="https://item.test/a", title="Guarded item", text="Body")]),
    )

    response = client.post("/api/admin/jobs/fetch-sources", json={"sourceIds": [str(source.id)], "limitPerSource": 1})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REAL_INGESTION_DISABLED"
    assert db_session.query(RawItem).count() == 0


def test_fetch_sources_dry_run_reports_without_writing(client, db_session, monkeypatch):
    monkeypatch.delenv("REAL_INGESTION_ENABLED", raising=False)
    get_settings.cache_clear()
    source = add_source(db_session, name="Allowed RSS", source_type=SourceType.news, url="https://feed.test/rss")
    db_session.commit()
    monkeypatch.setattr(
        rss_connector,
        "fetch",
        lambda url, *, limit=10: ConnectorResult(items=[FetchedItem(url="https://item.test/a", title="Dry run item", text="Body")]),
    )

    response = client.post("/api/admin/jobs/fetch-sources/dry-run", json={"sourceIds": [str(source.id)], "limitPerSource": 1})

    assert response.status_code == 200
    body = response.json()["pipelineRun"]
    assert body["parameters"]["dryRun"] is True
    assert body["fetchedCount"] == 1
    assert body["insertedCount"] == 0
    assert any(step["details"] and step["details"].get("wouldInsertCount") == 1 for step in body["steps"])
    assert client.get("/api/admin/raw-items", params={"dataOrigin": DataOrigin.real_ingestion.value}).json()["total"] == 0


def test_future_admin_jobs_remain_501(client):
    cluster_response = client.post("/api/admin/jobs/cluster-events")
    extract_response = client.post("/api/admin/jobs/extract-claims")

    assert cluster_response.status_code == 501
    assert extract_response.status_code == 501
    assert cluster_response.json()["error"]["code"] == "NOT_IMPLEMENTED"
