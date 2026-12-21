import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        "inline-flex h-5 items-center rounded border border-line bg-fill px-1.5 font-mono text-[11px] text-fg-muted",
        className,
      )}
    >
      {children}
    </kbd>
  );
}
