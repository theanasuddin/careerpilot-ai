import type { ReactNode } from "react";

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 space-y-1.5 [overflow-wrap:anywhere]">
        <h1 className="text-3xl font-bold tracking-tight text-fg">{title}</h1>
        {description ? <div className="text-sm text-fg-muted">{description}</div> : null}
      </div>
      {action}
    </header>
  );
}
