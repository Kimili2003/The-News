from collections.abc import Iterable
from uuid import UUID

from app.api.errors import api_error
from app.core.config import get_settings
from app.models import Claim, DataOrigin, Event, Evidence, RawItem


NON_REAL_ORIGINS = {DataOrigin.seed, DataOrigin.fixture}
REAL_DATA_ORIGINS = {
    DataOrigin.manual,
    DataOrigin.real_ingestion,
    DataOrigin.real_extraction,
    DataOrigin.review_approved,
    DataOrigin.imported,
}


def production_data_guard_enabled() -> bool:
    return True


def origin_values(origins: Iterable[DataOrigin]) -> list[str]:
    return [origin.value for origin in origins]


def is_non_real_origin(value: DataOrigin | str | None) -> bool:
    if value is None:
        return False
    origin = value if isinstance(value, DataOrigin) else DataOrigin(value)
    return origin in NON_REAL_ORIGINS


def query_without_dev_origins(query, model):
    if not hasattr(model, "data_origin"):
        return query
    return query.filter(~model.data_origin.in_(NON_REAL_ORIGINS))


def allowed_intelligence_origin(origin: DataOrigin | str | None) -> bool:
    return not is_non_real_origin(origin)


def claim_lineage_allowed(claim: Claim) -> bool:
    if is_non_real_origin(claim.data_origin):
        return False
    return claim.event is None or not is_non_real_origin(claim.event.data_origin)


def evidence_lineage_allowed(evidence: Evidence) -> bool:
    if is_non_real_origin(evidence.data_origin):
        return False
    if evidence.raw_item and is_non_real_origin(evidence.raw_item.data_origin):
        return False
    return evidence.claim is None or claim_lineage_allowed(evidence.claim)


def event_lineage_allowed(event: Event) -> bool:
    return not is_non_real_origin(event.data_origin)


def raw_item_lineage_allowed(raw_item: RawItem) -> bool:
    return not is_non_real_origin(raw_item.data_origin)


class RealIngestionDisabledError(RuntimeError):
    def __init__(self, pipeline_run_id: UUID):
        super().__init__("REAL_INGESTION_ENABLED must be true before fetch-sources can write RawItems.")
        self.pipeline_run_id = pipeline_run_id


def ensure_seed_data_allowed() -> None:
    settings = get_settings()
    if settings.seed_data_blocked:
        raise RuntimeError(
            "Seed data is blocked when APP_ENV is staging/production/real or REAL_INGESTION_ENABLED is true."
        )


def ensure_real_ingestion_write_enabled(pipeline_run_id: UUID) -> None:
    if not get_settings().real_ingestion_enabled:
        raise RealIngestionDisabledError(pipeline_run_id)


def ensure_real_raw_item_for_extraction(raw_item: RawItem) -> None:
    if production_data_guard_enabled() and not get_settings().real_extraction_enabled:
        raise api_error(
            403,
            "REAL_EXTRACTION_DISABLED",
            "Set REAL_EXTRACTION_ENABLED=true before running production extraction.",
            {"rawItemId": str(raw_item.id), "requiredFlag": "REAL_EXTRACTION_ENABLED"},
        )
    if raw_item.data_origin in NON_REAL_ORIGINS:
        raise api_error(
            409,
            "NON_REAL_RAW_ITEM_EXTRACTION_BLOCKED",
            "Seed or fixture RawItems cannot run real extraction.",
            {"rawItemId": str(raw_item.id), "dataOrigin": raw_item.data_origin.value},
        )


def ensure_real_review_item_for_approval(raw_item: RawItem) -> None:
    if raw_item.data_origin in NON_REAL_ORIGINS:
        raise api_error(
            409,
            "NON_REAL_EXTRACTION_APPROVAL_BLOCKED",
            "Seed or fixture extraction candidates cannot be approved into production intelligence records.",
            {"rawItemId": str(raw_item.id), "dataOrigin": raw_item.data_origin.value},
        )
