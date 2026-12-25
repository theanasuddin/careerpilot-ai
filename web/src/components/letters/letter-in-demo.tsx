"use client";

import { LoaderCircle, Play } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import type { WrittenTexts } from "@/lib/api/client";

/** What the demo has in place of the form: a recording for one of the jobs, and the checks for a
 * letter of one's own. */
export function LetterInDemo({
  applicationId,
  recorded,
  starting,
  error,
  onWatch,
  onOwn,
  onCancel,
}: {
  applicationId: string;
  recorded: WrittenTexts["recorded"];
  starting: boolean;
  error: unknown;
  onWatch: () => void;
  onOwn: () => void;
  onCancel?: () => void;
}) {
  const here = recorded?.application_id === applicationId;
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
              className="font-medium text-accent-text underline-offset-4 hover:underline"
            >
              watch how one wrote the letter to {recorded.company}
            </Link>
            , or paste one of your own here and see what the checks make of it.
          </>
        ) : (
          "The demo asks no models. Paste a letter of your own, and see what the checks make of it."
        )}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {here ? (
          <Button disabled={starting} onClick={onWatch}>
            {starting ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Play aria-hidden="true" />}
            Watch it being written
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
