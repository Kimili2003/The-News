import Link from "next/link";

export function Header() {
  return (
    <header className="app-header">
      <Link className="brand" href="/workspace">
        EvidenceIntel
      </Link>
      <nav aria-label="Primary navigation">
        <Link href="/workspace">Workspace</Link>
        <Link href="/topic-runs">History</Link>
        <Link href="/dashboard">Dashboard</Link>
        <Link href="/sources">Sources</Link>
        <Link href="/watchlists">Watchlists</Link>
        <Link href="/personalized">Personalized</Link>
        <span className="nav-sep" aria-hidden="true">·</span>
        <Link href="/raw-items">Raw Items</Link>
        <Link href="/admin/pipeline-runs">Pipeline Runs</Link>
      </nav>
    </header>
  );
}
