from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import SourceType, TopicRunStatus

DISCOVERY_CATEGORY_KEYS = frozenset(
    {
        "news",
        "encyclopedia",
        "forum",
        "hackernews",
        "academic",
        "github",
        "semantic_scholar",
        "huggingface",
        "github_issues",
    }
)


class TopicModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TopicRunCreateRequest(TopicModel):
    topic: str = Field(min_length=1, max_length=240)
    userId: UUID | None = None
    dateFrom: datetime | None = None
    dateTo: datetime | None = None
    sourceTypes: list[SourceType] = Field(
        default_factory=list,
        max_length=len(SourceType),
    )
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
        max_length=len(DISCOVERY_CATEGORY_KEYS),
    )
    includeCommunitySignals: bool = True
    requirePrimaryEvidence: bool = False
    minConfidence: float | None = Field(default=None, ge=0, le=100)
    minSignal: float | None = Field(default=None, ge=0, le=100)

    @field_validator("topic")
    @classmethod
    def validate_topic(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("topic must contain non-whitespace characters")
        return normalized

    @field_validator("sourceTypes")
    @classmethod
    def deduplicate_source_types(
        cls,
        values: list[SourceType],
    ) -> list[SourceType]:
        return list(dict.fromkeys(values))

    @field_validator("sourceCategories")
    @classmethod
    def validate_source_categories(cls, values: list[str]) -> list[str]:
        normalized = [value.strip().lower() for value in values]
        unknown = sorted(set(normalized) - DISCOVERY_CATEGORY_KEYS)
        if unknown:
            raise ValueError("unknown discovery categories: " + ", ".join(unknown))
        return list(dict.fromkeys(normalized))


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
    progress: dict | None = None
    counts: dict
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
