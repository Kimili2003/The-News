from sqlalchemy.orm import Session

from app.models import PersonalizationAuditLog


def log_personalization_read(db: Session, *, action: str, metadata: dict) -> None:
    """Placeholder audit hook for Step 11 read paths.

    Step 11 keeps personalization read-only with respect to event/claim/evidence
    truth fields. A later observability step can persist these audit records.
    """
    _ = db, action, metadata


def log_personalization_action(db: Session, *, watchlist_id=None, action: str, summary: str, metadata: dict | None = None) -> None:
    db.add(
        PersonalizationAuditLog(
            watchlist_id=watchlist_id,
            action=action,
            summary=summary,
            audit_metadata=_json_safe(metadata or {}),
        )
    )


def _json_safe(value):
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "value"):
        return value.value
    return str(value) if value.__class__.__module__ == "uuid" else value
