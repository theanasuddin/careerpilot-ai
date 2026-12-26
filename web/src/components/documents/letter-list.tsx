"use client";

import { PenLine } from "lucide-react";
import Link from "next/link";

import { Dotted } from "@/components/ui/dotted";
import { countOf } from "@/lib/agent";
import { useApplications } from "@/lib/api/applications";
import type { LetterStanding } from "@/lib/api/client";
import { postedPhrase } from "@/lib/jobs";

function standingOf({ state, at }: LetterStanding) {
  if (state === "writing") return "The letter is being written right now";
  if (state === "draft") return `A draft of the letter, last changed ${postedPhrase(at)}`;
  return (
    <>
      <span className="font-medium text-success">Letter approved</span> {postedPhrase(at)}
    </>
  );
}

/** Every cover letter and the answers to an employer's questions, the letter that changed last on
 * top. They live on the pages of their applications. */
export function LetterList() {
  const { data } = useApplications();
  if (!data) return null;
  const written = data.items
    .filter(({ letter, answers }) => letter || answers)
    .toSorted((a, b) => (b.letter?.at ?? b.moved_at).localeCompare(a.letter?.at ?? a.moved_at));

  return (
    <section aria-labelledby="letters-title" className="space-y-3">
      <h2 id="letters-title" className="text-lg font-semibold text-fg">
        Your letters and answers
      </h2>
      {written.length ? (
        <ul className="space-y-3">
          {written.map(({ id, job, letter, answers }) => (
            <li
              key={id}
              className="group relative flex items-start gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5"
            >
              <PenLine className="mt-0.5 size-5 shrink-0 text-fg-muted" aria-hidden="true" />
              <div className="min-w-0 space-y-1">
                <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
                  <Link
                    href={`/applications/${id}#${letter ? "letter" : "answers"}`}
                    className="after:absolute after:inset-0 after:rounded-xl"
                  >
                    {job.title}
                  </Link>
                </h3>
                <Dotted className="text-sm text-fg-muted">
                  {job.company.name}
                  {letter ? standingOf(letter) : null}
                  {answers ? countOf(answers, "answer") : null}
                </Dotted>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-fg-muted">
          None yet. A letter and the answers to an employer&apos;s questions are written on the page of a job
          that&apos;s{" "}
          <Link href="/applications" className="font-medium text-accent-text underline-offset-4 hover:underline">
            on your board
          </Link>
          .
        </p>
      )}
    </section>
  );
}
