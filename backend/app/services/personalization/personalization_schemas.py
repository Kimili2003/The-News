from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import SourceType, WatchlistMatchMode, WatchlistTargetType

DEV_USER_ID = UUID("00000000-0000-4000-8000-000000000011")


class WatchlistCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    userId: UUID = DEV_USER_ID
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None


class WatchlistPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None


class WatchlistItemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    targetType: WatchlistTargetType
    targetValue: str = Field(min_length=1, max_length=300)
    targetEntityId: UUID | None = None
    targetSourceId: UUID | None = None
    matchMode: WatchlistMatchMode = WatchlistMatchMode.exact

    @field_validator("targetValue")
    @classmethod
    def clean_value(cls, value: str) -> str:
        return value.strip()


class WatchlistItemPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    targetType: WatchlistTargetType | None = None
    targetValue: str | None = Field(default=None, min_length=1, max_length=300)
    targetEntityId: UUID | None = None
    targetSourceId: UUID | None = None
    matchMode: WatchlistMatchMode | None = None

    @field_validator("targetValue")
    @classmethod
    def clean_value(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class WatchlistPreferencePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minConfidence: float | None = Field(default=None, ge=0, le=100)
    minSignal: float | None = Field(default=None, ge=0, le=100)
    includeCommunitySignals: bool | None = None
    includeDisputedClaims: bool | None = None
    includeEvidenceGaps: bool | None = None
    preferredSourceTypes: list[SourceType] | None = None
    mutedSourceTypes: list[SourceType] | None = None


class PersonalizedBriefFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    watchlistId: UUID | None = None
    dateFrom: datetime | None = None
    dateTo: datetime | None = None
    minConfidence: float | None = Field(default=None, ge=0, le=100)
    minSignal: float | None = Field(default=None, ge=0, le=100)
    includeCommunitySignals: bool | None = None
    includeDisputed: bool | None = None
    includeEvidenceGaps: bool | None = None
    sourceTypes: list[SourceType] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)


class WatchlistMatchCandidate(BaseModel):
    watchlistItemId: UUID
    targetType: WatchlistTargetType
    targetValue: str
    matchedObjectType: str
    matchedObjectId: UUID
    matchMode: WatchlistMatchMode
    matchScore: float
    matchReasons: list[str] = Field(default_factory=list)
