"use client";

import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** Something that most people don't need to see, behind a line that says what it is. */
export function Fold({
  label,
  className,
  children,
}: {
  label: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <details className={cn("group", className)}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-fg-muted transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-[1.15em] shrink-0 transition-transform group-open:rotate-90" aria-hidden="true" />
        {label}
      </summary>
      <div className="mt-3">{children}</div>
    </details>
  );
}
