import Link from "next/link";

import { Card, CardHeader } from "@/components/ui/card";
import type { Market } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { languageSentence } from "@/lib/insights";
import { filtersToSearch, NO_FILTERS } from "@/lib/jobs";

import { Legend } from "./bar-row";

const CHOICES = [
  { key: "not_asked", label: "Not asked for", fill: "bg-fg/35" },
  { key: "plus", label: "A plus", fill: "bg-fg/60" },
  { key: "needed", label: "Needed", fill: "bg-fg/90" },
] as const;

/** How many of the jobs need Finnish, and what a language would open. */
export function FinnishCard({ market }: { market: Market }) {
  const { finnish, languages } = market;
  const total = CHOICES.reduce((sum, { key }) => sum + finnish[key], 0);
  return (
    <Card aria-labelledby="finnish-title">
      <CardHeader
        id="finnish-title"
        title="How many need Finnish"
        description="The jobs within your reach, and the ones that only a language keeps out of it."
      />
      {total ? (
        <>
          <div className="flex h-2.5 gap-0.5" aria-hidden="true">
            {CHOICES.filter(({ key }) => finnish[key]).map(({ key, fill }) => (
              <span
                key={key}
                className={cn("min-w-1 rounded-xs first:rounded-l-full last:rounded-r-full", fill)}
                style={{ flexGrow: finnish[key], flexBasis: 0 }}
              />
            ))}
          </div>
          <div className="mt-3">
            <Legend
              items={CHOICES.map(({ key, label, fill }) => ({
                fill,
                label: (
                  <>
                    {label} <span className="font-medium tabular-nums text-fg">{finnish[key].toLocaleString("en")}</span>
                  </>
                ),
              }))}
            />
          </div>
        </>
      ) : null}
      {languages.length ? (
        <ul className="mt-5 space-y-2 border-t border-line pt-4 text-sm leading-relaxed text-fg">
          {languages.map((gap) => (
            <li key={gap.code}>{languageSentence(gap)}</li>
          ))}
        </ul>
      ) : null}
      {finnish.needed ? (
        <p className="mt-4 text-sm">
          <Link
            href={`/jobs${filtersToSearch({ ...NO_FILTERS, finnish: ["needed"] })}`}
            className="font-medium text-accent-text underline-offset-4 hover:underline"
          >
            See the jobs that need Finnish
          </Link>
        </p>
      ) : null}
    </Card>
  );
}
