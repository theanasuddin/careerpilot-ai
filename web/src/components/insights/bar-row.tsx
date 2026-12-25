import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** One line of a bar chart: a name, a bar and its number. The whole line can be a link. */
export function BarRow({
  name,
  note,
  icon: Icon,
  iconTone,
  value,
  most,
  strong = true,
  says,
  href,
}: {
  name: string;
  /** A few words below the name. `says` has them too. */
  note?: string;
  icon?: LucideIcon;
  iconTone?: string;
  value: number;
  /** The longest bar's value. */
  most: number;
  /** The dark fill, or the lighter one of a chart with two. */
  strong?: boolean;
  /** What the line says to someone who can't see the bar, after its name. */
  says: string;
  href?: string;
}) {
  const line = (
    <>
      <span className="flex min-w-0 items-center gap-2 text-sm text-fg">
        {Icon ? <Icon className={cn("size-3.5 shrink-0", iconTone)} aria-hidden="true" /> : null}
        <span className="min-w-0 wrap-break-word leading-snug">
          {name}
          {note ? (
            <span className="block text-xs text-fg-muted" aria-hidden="true">
              {note}
            </span>
          ) : null}
        </span>
        <span className="sr-only">{says}</span>
      </span>
      <span className="flex items-center gap-2" aria-hidden="true">
        {value ? (
          <span
            className={cn("h-2.5 min-w-0.5 rounded-r transition-colors", strong ? "bg-fg/90" : "bg-fg/45")}
            style={{ width: `calc((100% - 3rem) * ${value / Math.max(most, 1)})` }}
          />
        ) : null}
        <span className="text-xs tabular-nums text-fg-muted">{value.toLocaleString("en")}</span>
      </span>
    </>
  );
  const classes =
    "grid grid-cols-2 items-center gap-3 rounded-lg px-2 py-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]";
  return (
    <li className="-mx-2">
      {href ? (
        <Link href={href} title={`${name}: ${says}`} className={cn(classes, "transition-colors hover:bg-line/40")}>
          {line}
        </Link>
      ) : (
        <div className={classes}>{line}</div>
      )}
    </li>
  );
}

/** The key to a chart: a square of each fill with what it stands for. */
export function Legend({ items }: { items: { fill: string; label: ReactNode }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-fg-muted">
      {items.map(({ fill, label }) => (
        <li key={fill} className="flex items-center gap-2">
          <span className={cn("size-2.5 rounded-xs", fill)} aria-hidden="true" />
          {label}
        </li>
      ))}
    </ul>
  );
}
