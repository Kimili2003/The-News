from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SourceType, TopicRunStatus


class TopicModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TopicRunCreateRequest(TopicModel):
    topic: str = Field(min_length=1, max_length=240)
    userId: UUID | None = None
    dateFrom: datetime | None = None
    dateTo: datetime | None = None
    sourceTypes: list[SourceType] = Field(default_factory=list)
    sourceCategories: list[str] = Field(
        # Default excludes Reddit (currently rate-limited by Cloudflare without
        # OAuth). hackernews / academic / news / encyclopedia all respond in
        # under 5s per query so we keep the default tight and fast.
        default_factory=lambda: ["news", "encyclopedia", "academic", "hackernews"],
        description=(
            "Discovery categories to crawl: news, encyclopedia, forum, "
            "hackernews, academic, github, semantic_scholar, huggingface, "
            "github_issues"
        ),
    )
    includeCommunitySignals: bool = True
    requirePrimaryEvidence: bool = False
    minConfidence: float | None = Field(default=None, ge=0, le=100)
    minSignal: float | None = Field(default=None, ge=0, le=100)


class TopicGraphRagRequest(TopicModel):
    question: str = Field(min_length=1, max_length=1000)


class TopicRunItem(TopicModel):
    id: UUID
    userId: UUID | None
    topic: str
    normalizedTopic: str
    language: str
    status: TopicRunStatus
    createdAt: datetime
    startedAt: datetime | None
    finishedAt: datetime | None
    rawItemsCount: int
    claimsCount: int
    evidenceCount: int
    eventsCount: int
    graphNodesCount: int
    graphEdgesCount: int
    finalReportId: UUID | None
    errorMessage: str | None
    metadata: dict | None = None


class TopicRunResponse(TopicModel):
    topicRun: dict


class TopicRunListResponse(TopicModel):
    items: list[dict]
    limit: int
    offset: int
    total: int


class TopicRunStatusResponse(TopicModel):
    topicRunId: UUID
    status: TopicRunStatus
    stages: list[dict]
    counts: dict
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
