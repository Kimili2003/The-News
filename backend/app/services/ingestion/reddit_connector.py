from app.services.ingestion.types import ConnectorResult


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    return ConnectorResult(
        items=[],
        skipped=True,
        message="reddit_connector_deferred: Reddit ingestion requires explicit API credentials and terms review.",
    )
