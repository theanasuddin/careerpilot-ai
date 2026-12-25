"use client";

import { ArrowRight, Check } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import { useClientValue } from "@/components/ui/use-client-value";
import { useApplications } from "@/lib/api/applications";
import { useBestMatches, usePicks } from "@/lib/api/queries";
import { soonPhrase } from "@/lib/applications";
import { cn } from "@/lib/cn";

const TRIED_KEY = "cp:demo-tried";

const readTried = () => sessionStorage.getItem(TRIED_KEY) ?? "";

type Idea = { key: string; title: string; body: string; href: string };

/** What a visitor of the demo can do first, so they see what the app is for in a few minutes. */
export function StartHere() {
  const id = useId();
  const tried = useClientValue(readTried, "").split(" ");
  // Storage tells nobody that it changed.
  const [, look] = useState(0);
  const { data: picks } = usePicks();
  const { data: best } = useBestMatches();
  const { data: applications } = useApplications();

  // The one that fits best has the most to show.
  const byFit = picks?.jobs.map((pick) => pick.job).toSorted((a, b) => (b.match?.score ?? 0) - (a.match?.score ?? 0));
  const job = byFit?.[0] ?? best?.items[0];
  const draft = applications?.items.find(({ letter }) => letter?.state === "draft");
  const invited = applications?.items.find(({ interview }) => interview);
  const ideas: Idea[] = [
    {
      key: "score",
      title: "See why a job got its score",
      body: "It comes from Mira's skills, experience and languages, and every point leads to a line in the ad or in her profile.",
      href: job ? `/jobs/${job.id}` : "/jobs?fit=strong",
    },
    {
      key: "agent",
      title: "Watch the agent look for jobs",
      body: "Give it a goal and follow each step. It asks before it saves anything.",
      href: "/agent",
    },
    ...(draft
      ? [
          {
            key: "letter",
            title: "Settle a sentence in a cover letter",
            body: `The letter to ${draft.job.company.name} says something that isn't on Mira's CV. Decide what happens to it, or watch a new one being written.`,
            href: `/applications/${draft.id}#letter`,
          },
        ]
      : []),
    ...(invited?.interview
      ? [
          {
            key: "interview",
            title: "Practise for an interview",
            body: `Mira talks to ${invited.job.company.name} ${soonPhrase(invited.interview.on)}. See what they're likely to ask, and answer one of the questions.`,
            href: `/applications/${invited.id}/interview`,
          },
        ]
      : []),
    {
      key: "board",
      title: "Move a card on the board",
      body: "From saved to offer, with notes, dates and what comes next. One employer waits for an answer.",
      href: "/applications",
    },
    {
      key: "insights",
      title: "Find out what's worth learning",
      body: "What the jobs within reach ask for, and which skill would open the most of them.",
      href: "/insights",
    },
  ];

  function tick(key: string) {
    if (!tried.includes(key)) sessionStorage.setItem(TRIED_KEY, [...tried, key].join(" ").trim());
    look((count) => count + 1);
  }

  return (
    <Card aria-labelledby={id}>
      <CardHeader
        id={id}
        title="Start here"
        description="Mira builds backends in Tampere and looks for a team that works in English. The open jobs are real. Those she has applied to are made up."
      />
      <ol className="-mx-3 -mb-2">
        {ideas.map(({ key, title, body, href }) => {
          const done = tried.includes(key);
          return (
            <li key={key} className="group relative flex items-start gap-4 rounded-lg px-3 py-2.5 transition-colors hover:bg-fill/60">
              <span
                className={cn(
                  "mt-0.5 grid size-5 shrink-0 place-items-center rounded-full ring-1",
                  done ? "bg-success/15 text-success ring-success/40" : "bg-fill ring-hue/70",
                )}
              >
                {done ? <Check className="size-3" aria-hidden="true" /> : null}
              </span>
              <div className="min-w-0 flex-1 space-y-0.5">
                <h3 className="text-sm font-medium text-fg group-hover:text-accent-text">
                  <Link href={href} onClick={() => tick(key)} className="after:absolute after:inset-0 after:rounded-lg">
                    {title}
                  </Link>
                  {done ? <span className="sr-only"> (done)</span> : null}
                </h3>
                <p className="text-sm text-fg-muted">{body}</p>
              </div>
              <ArrowRight
                className="mt-1 size-3.5 shrink-0 text-fg-muted transition-transform group-hover:translate-x-0.5 group-hover:text-accent-text"
                aria-hidden="true"
              />
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
