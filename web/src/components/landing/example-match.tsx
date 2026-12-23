import { Check, Minus } from "lucide-react";

import { Chip } from "@/components/ui/chip";
import { HairlineFrame } from "@/components/ui/hairline-frame";

const REASONS = [
  { met: true, text: "Python, FastAPI and PostgreSQL are all on your CV" },
  { met: true, text: "It asks for two years of backend work, and you have two and a half" },
  { met: true, text: "The team works in English" },
  { met: false, text: "Redis would be a plus, and it isn't on your CV" },
];

/** The best match in the demo, so whoever opens it finds this job there too. */
export function ExampleMatch() {
  return (
    <div className="relative mx-auto w-full max-w-sm">
      <HairlineFrame />
      <article className="rounded-xl bg-surface/70 p-5 shadow-sm ring-1 ring-line md:p-6">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-1">
            <p className="text-xs text-fg-muted">An example</p>
            <h2 className="text-base font-semibold leading-snug">Backend Developer (Python)</h2>
            <p className="text-sm text-fg-muted">
              <span className="text-fg">Kaarnavene Labs</span> · Tampere
            </p>
          </div>
          <p className="text-right leading-none">
            <span className="sr-only">Score </span>
            <span className="block text-4xl font-bold tracking-tight tabular-nums">91</span>
            <span className="mt-1.5 block text-xs font-medium">
              <span className="sr-only"> out of 100, </span>Strong
            </span>
          </p>
        </div>
        <ul className="mt-5 space-y-2.5 border-t border-line pt-5 text-sm">
          {REASONS.map(({ met, text }) => (
            <li key={text} className="flex items-start gap-2.5">
              {met ? (
                <Check className="mt-0.5 size-4 shrink-0 text-success" aria-label="Fits" />
              ) : (
                <Minus className="mt-0.5 size-4 shrink-0 text-fg-muted" aria-label="Missing" />
              )}
              <span className={met ? undefined : "text-fg-muted"}>{text}</span>
            </li>
          ))}
        </ul>
        <ul className="mt-5 flex flex-wrap gap-1.5" aria-label="About the job">
          <li><Chip>Hybrid</Chip></li>
          <li><Chip>Full-time</Chip></li>
          <li><Chip>Closes in 5 days</Chip></li>
        </ul>
      </article>
    </div>
  );
}
