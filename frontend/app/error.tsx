"use client";

import { useEffect } from "react";
import Link from "next/link";

export default function AppError({
  error,
  reset
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Keep diagnostics in the local console without exposing internals in the UI.
    console.error(error);
  }, [error]);

  return (
    <section className="state state-error app-error-boundary" role="alert">
      <span className="eyebrow">Something went wrong</span>
      <h1>This view could not be displayed.</h1>
      <p>Your stored research was not changed. Retry the view or return to Analyze.</p>
      <div className="state-actions">
        <button className="primary-button" onClick={reset} type="button">
          Try again
        </button>
        <Link className="secondary-button" href="/workspace">
          Return to Analyze
        </Link>
      </div>
    </section>
  );
}
