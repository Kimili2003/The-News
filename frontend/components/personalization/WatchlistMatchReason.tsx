export function WatchlistMatchReason({ reasons }: { reasons?: string[] }) {
  if (!reasons?.length) return null;
  return (
    <ul className="match-reasons" aria-label="Match reasons">
      {reasons.slice(0, 3).map((reason) => (
        <li key={reason}>{reason}</li>
      ))}
    </ul>
  );
}
