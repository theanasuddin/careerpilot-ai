import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** An amber line that asks someone to look at something. Not an error. */
export function CheckNote({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-start gap-1.5 text-xs text-warning", className)}>
      <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden="true" />
      <span>{children}</span>
    </span>
  );
}
