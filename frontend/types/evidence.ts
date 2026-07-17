import type { SupportType } from "./common";
import type { Source } from "./source";

export type Evidence = {
  id: string;
  claimId: string;
  sourceId: string;
  rawItemId?: string | null;
  url?: string | null;
  evidenceText?: string | null;
  supportType: SupportType;
  sourceReliabilityScore: number;
  extractedAt: string;
  source: Source;
};

