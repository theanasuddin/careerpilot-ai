import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/cn";

/** A rounded panel with a 1px ring, like the project cards on the portfolio. */
export function Card({ className, ...props }: ComponentProps<"section">) {
  return (
    <section
      className={cn("rounded-xl bg-surface/50 p-5 shadow-sm ring-1 ring-line md:p-6", className)}
      {...props}
    />
  );
}

export function CardHeader({
  title,
  description,
  action,
  id,
  alone,
  stacks,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  id?: string;
  /** Nothing follows it in the card, so it needs no space below. */
  alone?: boolean;
  /** The words and the button are both long, so on a phone the button goes below. */
  stacks?: boolean;
}) {
  return (
    <header
      className={cn(
        "flex items-start justify-between gap-4",
        stacks && "max-sm:flex-col max-sm:gap-3",
        !alone && "mb-5",
      )}
    >
      <div className="min-w-0 space-y-1 [overflow-wrap:anywhere]">
        <h2 id={id} className="text-lg font-semibold leading-tight text-fg">
          {title}
        </h2>
        {description ? <p className="text-sm text-fg-muted">{description}</p> : null}
      </div>
      {action}
    </header>
  );
}
