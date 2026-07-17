import { PersonalizedEventCard } from "./PersonalizedEventCard";
import type { PersonalizedEvent } from "@/types/personalization";

export function RisingSignalCard({ event }: { event: PersonalizedEvent }) {
  return <PersonalizedEventCard event={{ ...event, warning: event.warning ?? "High signal does not mean confirmed." }} />;
}
