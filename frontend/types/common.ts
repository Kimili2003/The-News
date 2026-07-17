export type EventStatus =
  | "weak_signal"
  | "reported"
  | "confirmed"
  | "disputed"
  | "debunked"
  | "resolved"
  | "developing";

export type ClaimType =
  | "verified_fact"
  | "reported_claim"
  | "community_signal"
  | "opinion"
  | "inference"
  | "prediction"
  | "disputed_claim";

export type ClaimStatus =
  | "confirmed"
  | "supported"
  | "unverified"
  | "disputed"
  | "contradicted"
  | "false"
  | "unclear";

export type SupportType =
  | "supports"
  | "contradicts"
  | "mentions"
  | "context"
  | "primary_evidence"
  | "secondary_report";

export type SourceType =
  | "official"
  | "government"
  | "company"
  | "academic"
  | "news"
  | "forum"
  | "social"
  | "github"
  | "database";

export const EVENT_STATUS_VALUES: EventStatus[] = [
  "weak_signal",
  "reported",
  "confirmed",
  "disputed",
  "debunked",
  "resolved",
  "developing"
];

export const CLAIM_TYPE_VALUES: ClaimType[] = [
  "verified_fact",
  "reported_claim",
  "community_signal",
  "opinion",
  "inference",
  "prediction",
  "disputed_claim"
];

export const CLAIM_STATUS_VALUES: ClaimStatus[] = [
  "confirmed",
  "supported",
  "unverified",
  "disputed",
  "contradicted",
  "false",
  "unclear"
];

export const SUPPORT_TYPE_VALUES: SupportType[] = [
  "supports",
  "contradicts",
  "mentions",
  "context",
  "primary_evidence",
  "secondary_report"
];

export const SOURCE_TYPE_VALUES: SourceType[] = [
  "official",
  "government",
  "company",
  "academic",
  "news",
  "forum",
  "social",
  "github",
  "database"
];

export type ApiErrorBody = {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
  };
};

