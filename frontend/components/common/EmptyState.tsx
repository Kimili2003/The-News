export function EmptyState({ message }: { message: string }) {
  return (
    <div className="state state-empty" role="status" aria-live="polite">
      {message}
    </div>
  );
}
