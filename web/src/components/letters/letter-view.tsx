"use client";

import { Check, ChevronRight, CircleCheck, LoaderCircle, Pencil } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { FieldError } from "@/components/ui/field";
import { UndoNote } from "@/components/ui/undo-note";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { countOf } from "@/lib/agent";
import type { SentenceDecision, WrittenText } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useLetter } from "@/lib/api/texts";
import { momentLabel } from "@/lib/applications";
import { checkedSentences, nextOpen, openLabel } from "@/lib/letters";

import { Exports } from "./exports";
import { LetterEditor } from "./letter-editor";
import { LetterMenu } from "./letter-menu";
import { LetterText, Legend } from "./letter-text";
import { SentencePanel } from "./sentence-panel";
import { WritingSteps } from "./writing-steps";

/** How long a change to a sentence can be taken back from the note at the bottom. */
const UNDO_MS = 10_000;

function Status({ letter }: { letter: WrittenText }) {
  const words = countOf(letter.words, "word");
  if (letter.approved_at) {
    return (
      <p className="flex items-center gap-1.5 text-sm text-fg-muted">
        <CircleCheck className="size-4 shrink-0 text-success" aria-hidden="true" />
        <span>
          <span className="font-medium text-fg">Approved</span> {momentLabel(letter.approved_at).replace("Today", "today")}. {words}.
        </span>
      </p>
    );
  }
  return (
    <p className="text-sm text-fg-muted">
      {letter.made_by ? "A draft" : "Yours"}, {words}.
    </p>
  );
}

/** A letter that's there: what to settle, the text itself, and approving it. */
export function LetterView({
  applicationId,
  letter,
  titleId,
  name,
  onNew,
}: {
  applicationId: string;
  letter: WrittenText;
  titleId: string;
  /** What it's called as a file. */
  name: string;
  onNew: () => void;
}) {
  const panelId = useId();
  const actions = useLetter(applicationId, letter.id);
  const { edit, approve, goBack, remove } = actions;
  const [open, setOpen] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [undo, setUndo] = useState<{ said: string; back: () => void } | null>(null);
  const sentences = checkedSentences(letter);
  const sentence = open === null ? undefined : sentences[open];
  const toSettle = letter.in_doubt + letter.could_be_plainer;

  useOnLeave(() => setUndo(null));
  useEffect(() => {
    if (!undo) return;
    const timer = window.setTimeout(() => setUndo(null), UNDO_MS);
    return () => window.clearTimeout(timer);
  }, [undo]);

  /** Offer to take a change back. One that was approved is kept, so it comes back approved. */
  function offerUndo(said: string) {
    const { approved_at: approved, body } = letter;
    setUndo({ said, back: () => (approved ? goBack.mutate() : edit.mutate(body)) });
  }

  function decide(decision: SentenceDecision) {
    if (!sentence) return;
    actions.decide.mutate(
      { sentence: sentence.text, decision },
      {
        onSuccess: (changed) => {
          // On to the next one that needs a look. This one, when there's something else about it.
          if (decision !== "reopen") setOpen(nextOpen(checkedSentences(changed), open ?? 0));
          if (decision === "remove") offerUndo("That sentence is out.");
          else setUndo(null);
        },
      },
    );
  }

  function sayAgain(wish: string | null) {
    if (!sentence) return;
    actions.sayAgain.mutate(
      { sentence: sentence.text, wish },
      { onSuccess: () => offerUndo("That sentence is new.") },
    );
  }

  /** What was open and what could be taken back belong to the text from before. */
  function settle() {
    setOpen(null);
    setUndo(null);
  }

  return (
    <div className="space-y-5">
      <header className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 id={titleId} className="text-lg font-semibold leading-tight text-fg">
            Cover letter
          </h2>
          <Status letter={letter} />
        </div>
        {editing ? null : (
          <div className="flex items-center gap-1">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setEditing(true);
                setUndo(null);
              }}
            >
              <Pencil aria-hidden="true" />
              Edit
            </Button>
            <LetterMenu
              letter={letter}
              onNew={onNew}
              onGoBack={() => goBack.mutate(undefined, { onSuccess: settle })}
              onDelete={() => setDeleting(true)}
            />
          </div>
        )}
      </header>

      {editing ? (
        <LetterEditor
          text={letter.body}
          button="Save"
          hint={letter.approved_at ? "After a change it needs your approval again." : undefined}
          pending={edit.isPending}
          error={edit.error}
          onSave={(body) =>
            edit.mutate(body, {
              onSuccess: () => {
                setEditing(false);
                setOpen(null);
              },
            })
          }
          onCancel={() => {
            edit.reset();
            setEditing(false);
          }}
        />
      ) : (
        <>
          {toSettle ? (
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
              <p role="status" className="text-sm text-fg">
                {openLabel(letter)}
              </p>
              <Button size="sm" variant="secondary" onClick={() => setOpen(nextOpen(sentences))}>
                {toSettle === 1 ? "Look at it" : "Go through them"}
              </Button>
            </div>
          ) : letter.approved_at ? null : (
            <p role="status" className="flex items-start gap-1.5 text-sm text-fg-muted">
              <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
              Every sentence rests on the ad, your profile or your word. Click one to see on what.
            </p>
          )}

          <LetterText letter={letter} open={open} panelId={panelId} onOpen={setOpen}>
            {sentence ? (
              <SentencePanel
                // What's typed in it is about this sentence.
                key={`${open}-${sentence.text}`}
                id={panelId}
                sentence={sentence}
                actions={actions}
                onDecide={decide}
                onSayAgain={sayAgain}
                onClose={() => setOpen(null)}
              />
            ) : null}
          </LetterText>
          <Legend letter={letter} />
          {letter.advice.map((text) => (
            <p key={text} className="text-sm text-fg-muted">
              {text}
            </p>
          ))}

          {letter.approved_at ? (
            <Exports applicationId={applicationId} letter={letter} name={name} />
          ) : (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <Button
                  disabled={letter.in_doubt > 0 || approve.isPending}
                  onClick={() => approve.mutate(undefined, { onSuccess: settle })}
                >
                  {approve.isPending ? (
                    <LoaderCircle className="animate-spin" aria-hidden="true" />
                  ) : (
                    <Check aria-hidden="true" />
                  )}
                  Approve
                </Button>
                <p className="text-sm text-fg-muted">
                  {letter.in_doubt
                    ? "First settle what's underlined."
                    : "It's true and you'd send it like this. Then you can download it."}
                </p>
              </div>
              <FieldError>{messageOf(approve.error)}</FieldError>
            </div>
          )}
          <FieldError>{messageOf(goBack.error)}</FieldError>

          {letter.steps.length ? (
            <details className="group">
              <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-sm text-fg-muted transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
                <ChevronRight className="size-4 transition-transform group-open:rotate-90" aria-hidden="true" />
                How it was written
              </summary>
              <div className="mt-4">
                <WritingSteps steps={letter.steps} />
              </div>
            </details>
          ) : null}
        </>
      )}

      {undo ? (
        <UndoNote
          onUndo={() => {
            undo.back();
            setUndo(null);
          }}
          onClose={() => setUndo(null)}
        >
          <span className="text-fg">{undo.said}</span>
        </UndoNote>
      ) : null}
      <ConfirmDialog
        open={deleting}
        onOpenChange={(next) => {
          setDeleting(next);
          if (!next) remove.reset();
        }}
        title="Delete this letter?"
        description={letter.has_previous ? "Both versions of it go. There's no way to get them back." : "There's no way to get it back."}
        confirm="Delete"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() => remove.mutate()}
      />
    </div>
  );
}
