export type TimelineItem = {
  id: string;
  eventId: string;
  happenedAt?: string | null;
  description: string;
  sourceId?: string | null;
  rawItemId?: string | null;
  confidenceScore: number;
  createdAt: string;
};

