"use client";

import { ChevronRight, Plus, Trash2 } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { countOf } from "@/lib/agent";
import type { WritingChoices, WritingPage, WritingSample } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useRemoveSample } from "@/lib/api/writing";
import { postedPhrase } from "@/lib/jobs";

import { Findings } from "./findings";
import { Passages } from "./passages";
import { SampleBox } from "./sample-box";

function Sample({ sample, onDelete }: { sample: WritingSample; onDelete: () => void }) {
  return (
    <li className="flex items-start gap-2 rounded-lg bg-surface p-3 ring-1 ring-line sm:px-4">
      <details className="group min-w-0 flex-1">
        <summary className="flex cursor-pointer list-none items-start gap-1.5 text-sm [&::-webkit-details-marker]:hidden">
          <ChevronRight
            className="mt-0.5 size-4 shrink-0 text-fg-muted transition-transform group-open:rotate-90"
            aria-hidden="true"
          />
          <span className="min-w-0">
            <span className="font-medium text-fg [overflow-wrap:anywhere]">{sample.title}</span>
            <span className="block text-fg-muted">
              {countOf(sample.words, "word")}, added {postedPhrase(sample.created_at)}
            </span>
          </span>
        </summary>
        <p className="mt-3 whitespace-pre-line pl-5.5 text-sm leading-relaxed text-fg [overflow-wrap:anywhere]">
          {sample.text}
        </p>
      </details>
      <Button size="icon" variant="ghost" aria-label={`Delete ${sample.title}`} onClick={onDelete} className="-my-1 -mr-1">
        <Trash2 aria-hidden="true" />
      </Button>
    </li>
  );
}

/** "About 60 more words, and we can tell how you write." */
function missing(words: number, there: number): string {
  // Nobody counts to 47.
  const about = Math.max(10, Math.ceil(words / 10) * 10);
  return there
    ? `That's a start. About ${about} more words in whole sentences, and we can tell how you write.`
    : "";
}

/** Texts of their own, what we found in them, and what a model gets to see. */
export function OwnWay({
  page,
  choices,
  onChoose,
}: {
  page: WritingPage;
  choices: WritingChoices;
  onChoose: (choices: WritingChoices) => void;
}) {
  const titleId = useId();
  const { samples, found, samples_at_most: most } = page;
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState<WritingSample | null>(null);
  const remove = useRemoveSample();
  useOnLeave(() => setDeleting(null));
  const isOpen = adding || !found;

  return (
    <Card id="own" aria-labelledby={titleId} className="scroll-mt-24 space-y-8">
      <div>
        <CardHeader
          id={titleId}
          title="Your own way"
          description="Give us something you wrote yourself, in English: an old letter, a long email, a page of your blog. What it's about doesn't matter. Rules count how you write, and nobody at an employer ever sees it."
        />
        <div className="space-y-3">
          {samples.length ? (
            <ul aria-label="Your texts" className="space-y-3">
              {samples.map((sample) => (
                <Sample key={sample.id} sample={sample} onDelete={() => setDeleting(sample)} />
              ))}
            </ul>
          ) : null}
          {found ? null : (
            <p role="status" className="text-sm text-fg empty:hidden">
              {missing(page.words_missing, samples.length)}
            </p>
          )}
          {samples.length >= most ? (
            <p className="text-xs text-fg-muted">That&apos;s as many as we need. More wouldn&apos;t tell us anything new.</p>
          ) : isOpen ? (
            <SampleBox onAdded={() => setAdding(false)} onCancel={found ? () => setAdding(false) : undefined} />
          ) : (
            <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
              <Plus aria-hidden="true" />
              Add another text
            </Button>
          )}
        </div>
      </div>
      {found ? (
        <>
          <Findings found={found} choices={choices} onChoose={onChoose} />
          <Passages page={page} choices={choices} onChoose={onChoose} />
        </>
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => {
          if (open) return;
          setDeleting(null);
          remove.reset();
        }}
        title={`Delete \u201c${deleting?.title ?? ""}\u201d?`}
        description="What we learned from it goes, too. Letters that are there stay the way they are."
        confirm="Delete"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() => deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
      />
    </Card>
  );
}
