"use client";

import { PenLine } from "lucide-react";
import Link from "next/link";

import { Dotted } from "@/components/ui/dotted";
import { useApplications } from "@/lib/api/applications";
import type { Application, LetterStanding } from "@/lib/api/client";
import { postedPhrase } from "@/lib/jobs";

type WithLetter = Application & { letter: LetterStanding };

function Standing({ letter: { state, at } }: { letter: LetterStanding }) {
  if (state === "writing") return "Being written right now";
  if (state === "draft") return `A draft, last changed ${postedPhrase(at)}`;
  return (
    <>
      <span className="font-medium text-success">Approved</span> {postedPhrase(at)}
    </>
  );
}

/** Every cover letter, the one that changed last on top. They live on the pages of their applications. */
export function LetterList() {
  const { data } = useApplications();
  if (!data) return null;
  const letters = data.items
    .filter((application): application is WithLetter => application.letter !== null)
    .toSorted((a, b) => b.letter.at.localeCompare(a.letter.at));

  return (
    <section aria-labelledby="letters-title" className="space-y-3">
      <h2 id="letters-title" className="text-lg font-semibold text-fg">
        Your cover letters
      </h2>
      {letters.length ? (
        <ul className="space-y-3">
          {letters.map(({ id, job, letter }) => (
            <li
              key={id}
              className="group relative flex items-start gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5"
            >
              <PenLine className="mt-0.5 size-5 shrink-0 text-fg-muted" aria-hidden="true" />
              <div className="min-w-0 space-y-1">
                <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
                  <Link href={`/applications/${id}`} className="after:absolute after:inset-0 after:rounded-xl">
                    {job.title}
                  </Link>
                </h3>
                <Dotted className="text-sm text-fg-muted">
                  {job.company.name}
                  <Standing letter={letter} />
                </Dotted>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-fg-muted">
          None yet. You can have one written on the page of a job that&apos;s{" "}
          <Link href="/applications" className="font-medium text-accent-text underline-offset-4 hover:underline">
            on your board
          </Link>
          .
        </p>
      )}
    </section>
  );
}
