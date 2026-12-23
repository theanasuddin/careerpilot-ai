import Link from "next/link";

import { cn } from "@/lib/cn";

import { LogoMark } from "./logo-mark";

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
