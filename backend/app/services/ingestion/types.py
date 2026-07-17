from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class FetchedItem:
    url: str
    title: str
    text: str | None = None
    snippet: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ConnectorResult:
    items: list[FetchedItem]
    skipped: bool = False
    message: str | None = None
