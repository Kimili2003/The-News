"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAVIGATION = [
  { href: "/workspace", label: "Analyze" },
  { href: "/collection", label: "Collection" },
  { href: "/topic-runs", label: "History" },
  { href: "/architecture", label: "How it works" }
];

function isCurrent(pathname: string, href: string) {
  if (href === "/topic-runs") return pathname.startsWith("/topic-runs");
  if (href === "/collection") {
    return pathname === "/collection" || pathname.startsWith("/events/");
  }
  return pathname === href;
}

export function Header() {
  const pathname = usePathname();

  return (
    <header className="app-header">
      <div className="app-header-inner">
        <Link className="brand" href="/workspace" aria-label="THENEWS home">
          <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
          <span>
            <strong>THENEWS</strong>
            <small>Evidence intelligence</small>
          </span>
        </Link>

        <nav aria-label="Primary navigation">
          {NAVIGATION.map((item) => {
            const current = isCurrent(pathname, item.href);
            return (
              <Link href={item.href} aria-current={current ? "page" : undefined} key={item.href}>
                {item.label}
              </Link>
            );
          })}
        </nav>

        <span className="open-source-note">
          <i aria-hidden="true" />
          Evidence first
        </span>
      </div>
    </header>
  );
}
