import Link from "next/link";

import { cn } from "@/lib/cn";

/** A compass needle pointing up and to the right, in the portfolio's red. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-7", className)} aria-hidden="true">
      <circle cx="16" cy="16" r="14" fill="none" stroke="currentColor" strokeOpacity="0.25" strokeWidth="1.5" />
      <path d="M24 8 L18.2 18.2 L8 24 L13.8 13.8 Z" fill="#FF2D2D" />
      <circle cx="16" cy="16" r="1.6" fill="currentColor" />
    </svg>
  );
}

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link
      href={href}
      className={cn("inline-flex items-center gap-2 rounded-md text-fg", className)}
      aria-label="CareerPilot home"
    >
      <LogoMark />
      <span className="text-base font-semibold tracking-tight">CareerPilot</span>
    </Link>
  );
}
