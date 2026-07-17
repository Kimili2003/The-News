import type { WatchlistItem } from "@/types/personalization";

export function WatchlistItemBadge({ item, onDelete }: { item: WatchlistItem; onDelete?: (id: string) => void }) {
  return (
    <span className="watchlist-item-badge">
      <span>{item.targetType}</span>
      <strong>{item.targetValue}</strong>
      <small>{item.matchMode}</small>
      {onDelete ? (
        <button aria-label={`Remove ${item.targetValue}`} type="button" onClick={() => onDelete(item.id)}>
          x
        </button>
      ) : null}
    </span>
  );
}
