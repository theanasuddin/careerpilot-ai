"use client";

import { LoaderCircle, Play } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { Problem } from "@/components/ui/problem";
import type { LetterInput, VoiceName, WrittenTexts } from "@/lib/api/client";
import { recordedTones, toneOptions } from "@/lib/writing";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** What the demo has in place of the form: recordings for one of the jobs, one for each tone, and
 * the checks for a letter of one's own. */
export function LetterInDemo({
  applicationId,
  texts: { recorded, usual_tone: usual },
  starting,
  error,
  onWatch,
  onOwn,
  onCancel,
}: {
  applicationId: string;
  texts: WrittenTexts;
  starting: boolean;
  error: unknown;
  onWatch: (wanted: LetterInput) => void;
  onOwn: () => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const here = recorded?.application_id === applicationId;
  const tones = recordedTones(recorded);
  const [picked, setPicked] = useState<VoiceName | null>(null);
  const tone = [picked, usual, "plain" as const].find((each) => each && tones.includes(each)) ?? tones[0] ?? "plain";
  const openings = recorded?.takes.filter((take) => take.tone === tone).map(({ opens }) => opens) ?? [];

  /** Nobody in the demo has said anything about the job, and a recording couldn't mind it. */
  const watch = (two: boolean) => () =>
    onWatch({ own_words: null, short: false, tone, opens: openings[0] ?? "them", two });

  return (
    <div className="space-y-5">
      <p className="text-sm leading-relaxed text-fg-muted">
        {here ? (
          "The demo asks no models, so this is a recording. One of them wrote the letter from this ad and Mira's profile, and you'll see every step of it."
        ) : recorded ? (
          <>
            The demo asks no models. You can{" "}
            <Link
              href={`/applications/${recorded.application_id}#letter`}
              className={linkClasses}
            >
              watch how one wrote the letter to {recorded.company}
            </Link>
            , or paste one of your own here and see what the checks make of it.
          </>
        ) : (
          "The demo asks no models. Paste a letter of your own, and see what the checks make of it."
        )}
      </p>
      {here && tones.length > 1 ? (
        <div className="space-y-2">
          <SingleChoiceChips
            name={`${id}-tone`}
            legend="Which tone?"
            options={toneOptions(tones)}
            value={tone}
            onChange={setPicked}
          />
          <p className="text-xs leading-relaxed text-fg-muted">
            {tones.includes("own") ? "\u201cLike you\u201d is how Mira writes. " : null}
            <Link href="/documents/writing" className={linkClasses}>
              What they sound like
            </Link>
          </p>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        {here ? (
          <Button disabled={starting} onClick={watch(false)}>
            {starting ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Play aria-hidden="true" />}
            Watch it being written
          </Button>
        ) : null}
        {here && openings.length > 1 ? (
          <Button variant="secondary" disabled={starting} onClick={watch(true)}>
            Watch two to choose from
          </Button>
        ) : null}
        <Button variant={here ? "ghost" : "secondary"} onClick={onOwn}>
          I have my own
        </Button>
        {onCancel ? (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        ) : null}
      </div>
      <Problem error={error} />
    </div>
  );
}
