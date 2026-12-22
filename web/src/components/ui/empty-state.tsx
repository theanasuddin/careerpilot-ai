import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Card } from "./card";

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
}: {
  icon: LucideIcon;
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <Card className="flex flex-col items-start gap-4 py-10 md:px-10 md:py-10">
      <span className="grid size-10 place-items-center rounded-lg bg-fill text-accent-text ring-1 ring-line">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <div className="max-w-prose space-y-1.5">
        <h2 className="text-lg font-semibold text-fg">{title}</h2>
        <div className="space-y-2 text-sm leading-relaxed text-fg-muted">{children}</div>
      </div>
      {action}
    </Card>
  );
}
