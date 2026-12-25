"use client";

import { ArrowUpRight, Download, LoaderCircle, Pencil, Plus } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import type { Preparation } from "@/lib/api/client";
import { useDownloadDay, useSavePoints } from "@/lib/api/interviews";

const MOST_POINTS = 5;

/** The things to get across, in one's own words. */
function PointsForm({
  applicationId,
  preparation,
  onDone,
}: {
  applicationId: string;
  preparation: Preparation;
  onDone: () => void;
}) {
  const save = useSavePoints(applicationId);
  const [points, setPoints] = useState(() => {
    const now = preparation.points.map(({ text }) => text);
    return now.length ? now : [""];
  });

  const put = (next: string[] | null) => save.mutate(next, { onSuccess: onDone });
  function submit(event: FormEvent) {
    event.preventDefault();
    put(points.flatMap((point) => point.trim() || []));
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      {points.map((point, index) => (
        <Textarea
          key={index}
          rows={2}
          maxLength={400}
          className="field-sizing-content min-h-16!"
          aria-label={`Point ${index + 1}`}
          value={point}
          onChange={(event) => setPoints(points.with(index, event.target.value))}
        />
      ))}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={save.isPending}>
          {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
        {points.length < MOST_POINTS ? (
          <Button size="sm" variant="ghost" onClick={() => setPoints([...points, ""])}>
            <Plus aria-hidden="true" />
            One more
          </Button>
        ) : null}
        {preparation.own_points ? (
          <Button size="sm" variant="ghost" disabled={save.isPending} onClick={() => put(null)}>
            Back to ours
          </Button>
        ) : (
          <Button size="sm" variant="ghost" onClick={onDone}>
            Cancel
          </Button>
        )}
      </div>
      <Problem error={save.error} />
    </form>
  );
}

/** What to have in one's head on the day, and the page to take along. */
export function DayCard({ applicationId, preparation }: { applicationId: string; preparation: Preparation }) {
  const titleId = useId();
  const [changing, setChanging] = useState(false);
  const page = useDownloadDay(applicationId);
  const { points, gap } = preparation;
  return (
    <Card aria-labelledby={titleId} className="space-y-5">
      <CardHeader
        id={titleId}
        title="What to get across"
        description="Whatever they ask, these should have come up by the end."
        alone
        action={
          changing ? undefined : (
            <Button size="icon" variant="ghost" aria-label="Change what to get across" title="Change" onClick={() => setChanging(true)}>
              <Pencil aria-hidden="true" />
            </Button>
          )
        }
      />
      {changing ? (
        <PointsForm applicationId={applicationId} preparation={preparation} onDone={() => setChanging(false)} />
      ) : points.length ? (
        <ol className="space-y-3">
          {points.map(({ text, where }, index) => (
            <li key={text} className="flex gap-3 text-sm leading-relaxed">
              <span className="font-mono text-xs leading-6 text-accent-text" aria-hidden="true">
                {index + 1}
              </span>
              <span className="min-w-0 [overflow-wrap:anywhere]">
                <span className="text-fg">{text}</span>
                {where ? <span className="block text-xs text-fg-muted">{where}</span> : null}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm text-fg-muted">
          Your profile has no work or projects yet that we could choose from. Write down two or three things yourself.
        </p>
      )}
      {gap && !changing ? (
        <div className="space-y-1 border-t border-line pt-4 text-sm leading-relaxed [overflow-wrap:anywhere]">
          <p className="font-medium text-fg">If they ask about what&apos;s missing</p>
          <p className="text-fg-muted">{gap}</p>
        </div>
      ) : null}
      <div className="space-y-2 border-t border-line pt-4">
        <Button variant="secondary" className="w-full" disabled={page.isPending} onClick={() => page.mutate()}>
          {page.isPending ? (
            <LoaderCircle className="animate-spin" aria-hidden="true" />
          ) : (
            <Download aria-hidden="true" />
          )}
          Page for the day (PDF)
        </Button>
        <p className="text-xs leading-relaxed text-fg-muted">
          When and where, these points, your notes, and what to ask, in the design of your CV.
        </p>
        <Problem error={page.error} />
      </div>
    </Card>
  );
}

/** Rules that help, with who says so. */
export function GoodToKnow({ notes }: { notes: Preparation["good_to_know"] }) {
  const titleId = useId();
  if (!notes.length) return null;
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader id={titleId} title="Good to know" />
      <ul className="space-y-5">
        {notes.map(({ title, text, source, url }) => (
          <li key={title} className="space-y-1 text-sm leading-relaxed">
            <h3 className="font-medium text-fg">{title}</h3>
            <p className="text-fg-muted">{text}</p>
            {source && url ? (
              <a
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs text-fg-muted underline underline-offset-4 hover:text-fg"
              >
                {source}
                <ArrowUpRight className="size-3" aria-hidden="true" />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            ) : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}
