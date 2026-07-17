import type { SourceType } from "./common";

export type Source = {
  id: string;
  name: string;
  sourceType: SourceType;
  reliabilityScore: number;
  url?: string | null;
  domainExpertise?: string[] | null;
};

export type SourceSummary = Record<SourceType, number>;

