"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { PulseDot } from "@/components/ui/pulse-dot";
import { useAgent } from "@/lib/api/agent";
import { cn } from "@/lib/cn";

import { isActive, MAIN_NAV, type NavItem } from "./nav-items";

/** A dot after "Agent" while it works, and one of another colour while it waits for an answer. */
function AgentDot() {
  const { data: agent } = useAgent();
  const standing = (["waiting", "working"] as const).find((status) =>
    agent?.chats.some((chat) => chat.status === status),
  );
  if (!standing) return null;
  return (
    <>
      <span className="sr-only">{standing === "waiting" ? "(waiting for your answer)" : "(at work)"}</span>
      {standing === "waiting" ? (
        <span className="ml-auto size-2 rounded-full bg-hue" aria-hidden="true" />
      ) : (
        <PulseDot className="relative ml-auto size-2" />
      )}
    </>
  );
}

export function NavLink({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  const pathname = usePathname();
  const active = isActive(pathname, item.href);
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
        active
          ? "bg-surface font-medium text-fg ring-1 ring-inset ring-line before:absolute before:inset-y-2 before:-left-px before:w-0.5 before:rounded-full before:bg-hue"
          : "text-fg-muted hover:bg-surface hover:text-fg",
      )}
    >
      <Icon className={cn("size-4 shrink-0", active && "text-accent-text")} aria-hidden="true" />
      {item.label}
      {item.href === "/agent" ? <AgentDot /> : null}
    </Link>
  );
}

export function NavList({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main">
      <ul className="space-y-1">
        {MAIN_NAV.map((item) => (
          <li key={item.href}>
            <NavLink item={item} onNavigate={onNavigate} />
          </li>
        ))}
      </ul>
    </nav>
  );
}
