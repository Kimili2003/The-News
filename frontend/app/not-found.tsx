import Link from "next/link";

export default function NotFound() {
  return (
    <section className="state app-error-boundary">
      <span className="eyebrow">404 · Not found</span>
      <h1>This evidence trail does not exist.</h1>
      <p>The link may be outdated, or the record may have been removed.</p>
      <div className="state-actions">
        <Link className="primary-button" href="/workspace">
          Start an analysis
        </Link>
        <Link className="secondary-button" href="/topic-runs">
          Open History
        </Link>
      </div>
    </section>
  );
}
