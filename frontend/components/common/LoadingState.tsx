export function LoadingState({ message = "Loading evidence-backed intelligence..." }: { message?: string }) {
  return (
    <div className="state state-loading" role="status" aria-live="polite" aria-busy="true">
      <span className="loading-indicator" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}
