"use client";

import { LoaderCircle, PenLine, Trash2 } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import type { WrittenText, WrittenTexts } from "@/lib/api/client";
import { useAddStory } from "@/lib/api/stories";
import { useText, type WriteAnswer } from "@/lib/api/texts";
import { charsLabel, countChars } from "@/lib/letters";
import { postedPhrase } from "@/lib/jobs";
import { MAX_STORY } from "@/lib/stories";

/** What the person told another employer who asked the same. */
function Earlier({ earlier, onUse }: { earlier: NonNullable<WrittenText["earlier"]>; onUse: () => void }) {
  return (
    <figure className="space-y-3 rounded-lg bg-surface p-4 text-sm leading-relaxed ring-1 ring-line">
      <figcaption className="text-fg-muted">
        You told {earlier.company} {postedPhrase(earlier.at)}:
      </figcaption>
      <blockquote className="whitespace-pre-line text-fg [overflow-wrap:anywhere]">{earlier.body}</blockquote>
      <Button size="sm" variant="secondary" onClick={onUse}>
        Start from this
      </Button>
    </figure>
  );
}

/** A question without an answer yet: the person's own words, as they are or to be written up. */
export function AnswerStart({
  applicationId,
  text,
  texts,
  write,
  onStarted,
  onCancel,
}: {
  applicationId: string;
  text: WrittenText;
  texts: WrittenTexts;
  write: WriteAnswer;
  onStarted?: () => void;
  /** Go back to the answer that's there. */
  onCancel?: () => void;
}) {
  const id = useId();
  const { edit, remove } = useText(applicationId, text.id);
  const [words, setWords] = useState(text.own_words ?? "");
  const { only_you: onlyYou, asks, story, earlier, max_chars: room } = text;
  // The demo asks no models, but the checks look at an answer that a visitor types.
  const inDemo = useInDemo();
  const canDraft = !onlyYou && !inDemo && texts.can_write && texts.answers_left > 0;
  // What they tell here may answer the same question elsewhere.
  const [keep, setKeep] = useState(false);
  const addStory = useAddStory();
  const busy = addStory.isPending || edit.isPending || write.isPending || remove.isPending;
  const typed = words.trim();
  const canKeep = story !== null && typed.length > 0 && typed.length <= MAX_STORY;

  /** Whether the rest can go on. */
  async function keepIt(): Promise<boolean> {
    if (!story || !canKeep || !keep) return true;
    return addStory.mutateAsync({ topic: story, text: typed }).then(() => true, () => false);
  }

  async function save() {
    if (await keepIt()) edit.mutate(typed, { onSuccess: onStarted });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (!canDraft) return typed ? save() : undefined;
    if (await keepIt()) write.mutate({ id: text.id, own_words: typed || null }, { onSuccess: onStarted });
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-4">
      {onlyYou ? <p className="text-sm text-fg-muted">{onlyYou}</p> : null}
      {asks ? (
        <p className="text-sm leading-relaxed text-fg">
          <span className="text-fg-muted">Your profile doesn&apos;t answer this. </span>
          {asks}
        </p>
      ) : null}
      {earlier ? <Earlier earlier={earlier} onUse={() => setWords(earlier.body)} /> : null}
      <Field
        id={`${id}-words`}
        label={onlyYou || !canDraft ? "Your answer" : "What would you say?"}
        optional={canDraft && !asks}
        hint={canDraft ? "A few words are enough. The answer builds on them." : undefined}
      >
        <Textarea
          id={`${id}-words`}
          aria-describedby={canDraft ? `${id}-words-hint` : undefined}
          value={words}
          maxLength={canDraft ? 2000 : 8000}
          onChange={(event) => setWords(event.target.value)}
          className="min-h-16! field-sizing-content"
        />
      </Field>
      {canKeep ? (
        <label className="flex w-fit cursor-pointer items-start gap-2.5 text-sm leading-relaxed text-fg">
          <input
            type="checkbox"
            checked={keep}
            onChange={(event) => setKeep(event.target.checked)}
            className="mt-0.5 size-4 shrink-0 accent-accent-fill"
          />
          <span>
            Keep it on my profile, for the next employer who asks
            <span className="block text-xs text-fg-muted">It goes under More about you, and never on your CV.</span>
          </span>
        </label>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        {canDraft ? (
          <>
            <Button type="submit" size="sm" disabled={busy || (Boolean(asks) && !typed)}>
              {write.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <PenLine aria-hidden="true" />}
              Write an answer
            </Button>
            {typed ? (
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => void save()}>
                Use my words as they are
              </Button>
            ) : null}
          </>
        ) : (
          <Button type="submit" size="sm" disabled={busy || !typed}>
            {edit.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            Save
          </Button>
        )}
        {onCancel ? (
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        ) : (
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => remove.mutate()}>
            <Trash2 aria-hidden="true" />
            Delete the question
          </Button>
        )}
        {typed && !canDraft ? (
          <p className="ml-auto text-xs tabular-nums text-fg-muted">{charsLabel(countChars(words), room)}</p>
        ) : null}
      </div>
      <Problem error={addStory.error ?? edit.error ?? write.error ?? remove.error} />
    </form>
  );
}
