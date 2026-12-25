import { ArrowRight, Check, Minus } from "lucide-react";
import Link from "next/link";

import { Card, CardHeader } from "@/components/ui/card";
import type { Market } from "@/lib/api/client";
import { jobsAsking, jobsCount, moreMatches } from "@/lib/insights";

import { BarRow, Legend } from "./bar-row";

/** The skills that the jobs within reach name as a must. */
export function AskedSkills({ market }: { market: Market }) {
  const most = market.skills[0]?.asked_by ?? 0;
  return (
    <Card aria-labelledby="asked-title">
      <CardHeader
        id="asked-title"
        title="What they ask for"
        description={
          market.jobs === 1
            ? "The skills that the one job within your reach names as a must."
            : `The skills that the ${jobsCount(market.jobs)} within your reach name as a must.`
        }
      />
      {market.skills.length ? (
        <>
          <Legend
            items={[
              { fill: "bg-fg/90", label: "On your profile" },
              { fill: "bg-fg/45", label: "Not on it" },
            ]}
          />
          <ul className="mt-3">
            {market.skills.map(({ skill, asked_by, known, through }) => (
              <BarRow
                key={skill}
                name={skill}
                note={through ? `You know ${through}` : undefined}
                icon={known ? Check : Minus}
                iconTone={known ? "text-success" : "text-fg-muted"}
                value={asked_by}
                most={most}
                strong={known}
                says={`${jobsCount(asked_by)}, ${through ? `you know ${through}` : known ? "on your profile" : "not on your profile"}`}
                href={jobsAsking(skill)}
              />
            ))}
          </ul>
        </>
      ) : (
        <p className="text-sm leading-relaxed text-fg-muted">
          None of them names a skill we know. Wider places or more job titles in{" "}
          <Link href="/settings" className="font-medium text-accent-text underline-offset-4 hover:underline">
            Settings
          </Link>{" "}
          bring more jobs within reach.
        </p>
      )}
    </Card>
  );
}

/** The skills they lack that would turn the most jobs into strong matches. */
export function WorthLearning({ market }: { market: Market }) {
  const gaps = market.to_learn;
  const helps = gaps.some((gap) => gap.opens > 0);
  return (
    <Card aria-labelledby="learn-title" className="flex flex-col">
      <CardHeader
        id="learn-title"
        title="Worth learning next"
        description={
          helps
            ? "We scored every job again as if you had one more skill on your profile."
            : gaps.length
              ? "No single skill would make more of these jobs a strong match. These come up most."
              : "You have every skill that these jobs name as a must."
        }
      />
      {gaps.length ? (
        <>
          <ol className="-my-1 divide-y divide-line">
            {gaps.map(({ skill, asked_by, opens }) => (
              <li key={skill}>
                <Link
                  href={jobsAsking(skill)}
                  className="group flex items-center justify-between gap-4 py-3 text-sm"
                >
                  <span className="min-w-0">
                    <span className="block font-medium text-fg group-hover:text-accent-text">{skill}</span>
                    <span className="block text-xs text-fg-muted">
                      {jobsCount(asked_by)} {asked_by === 1 ? "asks" : "ask"} for it
                    </span>
                  </span>
                  {opens ? <span className="shrink-0 text-right text-fg max-sm:max-w-28">{moreMatches(opens)}</span> : null}
                </Link>
              </li>
            ))}
          </ol>
          <p className="mt-auto border-t border-line pt-4 text-sm leading-relaxed text-fg-muted">
            Know one of these already?{" "}
            <Link
              href="/profile#skills"
              className="group inline-flex items-center gap-1 font-medium text-accent-text"
            >
              Add it to your profile
              <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
            </Link>
          </p>
        </>
      ) : null}
    </Card>
  );
}
