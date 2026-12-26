"use client";

import { PenLine, Square } from "lucide-react";
import { useId } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { Problem } from "@/components/ui/problem";
import { countOf } from "@/lib/agent";
import type { AttachmentDetail, Spot } from "@/lib/api/client";
import { joined, SHOWS } from "@/lib/attachments";

import type { Bars } from "./use-bars";

const kindsOf = (spots: Spot[]) => [...new Set(spots.flatMap(({ kind }) => kind ?? []))];

/** What stands there in the open, and the black bars over it. */
export function PrivateCard({
  attachment,
  bars: { bars, change, open, error, saving },
  drawing,
  onDraw,
}: {
  attachment: AttachmentDetail;
  bars: Bars;
  drawing: boolean;
  onDraw: (drawing: boolean) => void;
}) {
  const titleId = useId();
  const visible = joined(kindsOf(open).map((kind) => SHOWS[kind]));
  const picked = bars.filter(({ kind }) => !kind).length;
  const covered = joined([
    ...kindsOf(bars).map((kind) => SHOWS[kind]),
    ...(picked ? [countOf(picked, "place you picked", "places you picked")] : []),
  ]);
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="What nobody needs to see"
        description="A black bar goes over it, in every copy that you download or send. Your own file stays as it is."
      />
      <div className="space-y-4 text-sm">
        {open.length ? (
          <div className="space-y-3">
            <CheckNote className="text-sm">Anyone who gets this file can read {visible}.</CheckNote>
            <Button size="sm" disabled={saving} onClick={() => change([...bars, ...open])}>
              <Square className="fill-current" aria-hidden="true" />
              Cover it
            </Button>
          </div>
        ) : null}
        {covered ? (
          <p className="leading-relaxed text-fg">
            Covered: {covered}.{" "}
            <button
              type="button"
              onClick={() => change([])}
              className="font-medium text-accent-text underline-offset-4 hover:underline"
            >
              Show everything again
            </button>
          </p>
        ) : null}
        {!open.length && !covered ? (
          <p className="leading-relaxed text-fg-muted">
            {!attachment.is_read
              ? "Landswell couldn't read this one. Have a look yourself: does it show your personal identity code?"
              : attachment.is_scan
                ? "We found no personal identity code and no date of birth. It's a picture, though, so have a look yourself."
                : "No personal identity code and no date of birth in it."}
          </p>
        ) : null}
        {attachment.signed && bars.length ? (
          <p className="text-xs leading-relaxed text-fg-muted">
            It&apos;s signed digitally, and a copy with bars loses the signature.
          </p>
        ) : null}
        <div className="space-y-2">
          <Button
            size="sm"
            variant={drawing ? "primary" : "secondary"}
            aria-pressed={drawing}
            onClick={() => onDraw(!drawing)}
          >
            <PenLine aria-hidden="true" />
            {drawing ? "Done" : bars.length || open.length ? "Cover something else" : "Cover something"}
          </Button>
          {drawing ? (
            <p role="status" className="text-xs leading-relaxed text-fg-muted">
              Draw a box over it on the page.
            </p>
          ) : null}
        </div>
        <Problem error={error} />
      </div>
    </Card>
  );
}
