export function LoadingState({ message = "Loading evidence-backed intelligence..." }: { message?: string }) {
  return <div className="state state-loading">{message}</div>;
}

