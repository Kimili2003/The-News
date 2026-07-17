import type { AskSuggestion } from "@/types/personalization";

export function WatchlistAskSuggestions({ suggestions }: { suggestions: AskSuggestion[] }) {
  if (!suggestions.length) return null;
  return (
    <section className="section-band">
      <h2>Ask Suggestions</h2>
      <ul className="suggestion-list">
        {suggestions.map((suggestion) => (
          <li key={`${suggestion.question}-${suggestion.claimId ?? "event"}`}>{suggestion.question}</li>
        ))}
      </ul>
    </section>
  );
}
