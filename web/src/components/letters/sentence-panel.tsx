"use client";

import { Check, LoaderCircle, RotateCw, Trash2, X } from "lucide-react";
import { useState, type FormEvent } from "react";

import { SourceLines } from "@/components/jobs/source-lines";
import { Button } from "@/components/ui/button";
import { FieldError, Input } from "@/components/ui/field";
import type { CheckedSentence, SentenceDecision } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import type { LetterActions } from "@/lib/api/texts";
import { couldBePlainer, isInDoubt } from "@/lib/letters";

function titleOf(sentence: CheckedSentence): string {
  if (isInDoubt(sentence)) return "Is this true?";
  if (couldBePlainer(sentence)) return "This could sound more like you";
  return "What this rests on";
}

/** Why a sentence has a mark, the lines behind it, and what to do about it. */
export function SentencePanel({
  id,
  sentence,
  actions: { decide, sayAgain },
  onDecide,
  onSayAgain,
  onClose,
}: {
  id: string;
  sentence: CheckedSentence;
  actions: Pick<LetterActions, "decide" | "sayAgain">;
  onDecide: (decision: SentenceDecision) => void;
  onSayAgain: (wish: string | null) => void;
  onClose: () => void;
}) {
  const [wish, setWish] = useState("");
  const doubt = isInDoubt(sentence);
  const plainer = couldBePlainer(sentence);
  const settled = sentence.vouched || sentence.kept;
  const busy = decide.isPending || sayAgain.isPending;
  const sources = sentence.ad.length + sentence.profile.length;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!busy) onSayAgain(wish.trim() || null);
  }

  return (
    <section
      id={id}
      aria-label="About this sentence"
      className="-mx-2.5 my-4 animate-fade space-y-4 rounded-lg bg-surface p-4 text-sm leading-relaxed ring-1 ring-line sm:mx-0"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1.5">
          <h3 className="font-semibold leading-snug text-fg">{titleOf(sentence)}</h3>
          {doubt || sentence.vouched ? sentence.doubts.map((text) => <p key={text} className="text-fg-muted">{text}</p>) : null}
          {sentence.vouched ? <p className="text-fg">You said it&apos;s true.</p> : null}
          {plainer || sentence.kept ? sentence.habits.map((text) => <p key={text} className="text-fg-muted">{text}</p>) : null}
          {sentence.kept ? <p className="text-fg">You kept it as it is.</p> : null}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="-mr-1 -mt-1 grid size-7 shrink-0 place-items-center rounded-md text-fg-muted transition-colors hover:bg-line/70 hover:text-fg"
        >
          <X className="size-4" aria-hidden="true" />
          <span className="sr-only">Close</span>
        </button>
      </div>

      {sources ? (
        <dl className="space-y-3 border-l border-line pl-3">
          <SourceLines from={doubt ? "Closest in the ad" : "In the ad"} lines={sentence.ad} />
          <SourceLines from={doubt ? "Closest on your profile" : "On your profile"} lines={sentence.profile} />
        </dl>
      ) : sentence.doubts.length || plainer ? null : (
        <p className="text-fg-muted">Nothing in the ad or on your profile is close to this, and it claims nothing that needs it.</p>
      )}

      <div className="flex flex-wrap gap-2">
        {doubt ? (
          <Button size="sm" disabled={busy} onClick={() => onDecide("vouch")}>
            <Check aria-hidden="true" />
            Yes, it&apos;s true
          </Button>
        ) : plainer ? (
          <Button size="sm" variant="secondary" disabled={busy} onClick={() => onDecide("keep")}>
            <Check aria-hidden="true" />
            Keep it like this
          </Button>
        ) : settled ? (
          <Button size="sm" variant="secondary" disabled={busy} onClick={() => onDecide("reopen")}>
            Take that back
          </Button>
        ) : null}
        <Button size="sm" variant={doubt || plainer ? "secondary" : "ghost"} disabled={busy} onClick={() => onDecide("remove")}>
          <Trash2 aria-hidden="true" />
          Take it out
        </Button>
      </div>

      <form onSubmit={submit} className="flex flex-wrap gap-2 sm:flex-nowrap">
        <Input
          aria-label="What to change"
          placeholder={doubt ? "What's true instead?" : "Shorter, or with a number"}
          value={wish}
          maxLength={300}
          onChange={(event) => setWish(event.target.value)}
          className="h-8 py-1!"
        />
        <Button type="submit" size="sm" variant="secondary" disabled={busy}>
          {sayAgain.isPending ? (
            <LoaderCircle className="animate-spin" aria-hidden="true" />
          ) : (
            <RotateCw aria-hidden="true" />
          )}
          Write it again
        </Button>
      </form>
      <FieldError>{messageOf(decide.error ?? sayAgain.error)}</FieldError>
    </section>
  );
}
