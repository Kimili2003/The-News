import type { Watchlist } from "@/types/personalization";

export function WatchlistCard({ watchlist, selected, onSelect }: { watchlist: Watchlist; selected: boolean; onSelect: (id: string) => void }) {
  return (
    <button className={selected ? "watchlist-card selected" : "watchlist-card"} type="button" onClick={() => onSelect(watchlist.id)}>
      <strong>{watchlist.name}</strong>
      <span>{watchlist.description ?? "Declared watchlist interest"}</span>
      <small>{watchlist.itemCount} items</small>
    </button>
  );
}
