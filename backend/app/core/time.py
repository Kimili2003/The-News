"""UTC time helpers shared by models and services."""

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """Normalize database and API datetimes to timezone-aware UTC.

    PostgreSQL preserves timezone information for ``TIMESTAMPTZ`` values,
    while SQLite drops it in tests and local scratch databases. Normalizing at
    comparison boundaries keeps ordering deterministic across both backends.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
