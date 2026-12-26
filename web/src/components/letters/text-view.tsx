"use client";

import { Check, ChevronRight, CircleCheck, Columns2, LoaderCircle, Pencil } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { useAddingSkills } from "@/components/profile/use-adding-skills";
import { Button, ButtonLink } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { BottomNote, UndoNote } from "@/components/ui/undo-note";
import { useUndoable } from "@/components/ui/use-undoable";
import { countOf } from "@/lib/agent";
import type { SentenceDecision, WrittenText } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useText } from "@/lib/api/texts";
import { joined } from "@/lib/attachments";
import { momentLabel } from "@/lib/applications";
import { cn } from "@/lib/cn";
import { charsLabel, checkedSentences, countOpen, nextOpen, openLabel } from "@/lib/letters";
import { compareHref, inTone, isOneOfTwo, tellApart } from "@/lib/writing";

import { Legend, MarkedText } from "./marked-text";
import { SentencePanel } from "./sentence-panel";
import { TextEditor } from "./text-editor";
import { TextMenu } from "./text-menu";
import { WritingSteps } from "./writing-steps";

function Status({ text }: { text: WrittenText }) {
  const size = text.kind === "letter" ? countOf(text.words, "word") : charsLabel(text.chars, text.max_chars);
  // Nobody has to approve what only they could know.
  if (text.approved_at && !text.only_you) {
    return (
      <p className="flex items-start gap-1.5 text-sm text-fg-muted">
        <CircleCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
        <span>
          <span className="font-medium text-fg">Approved</span> {momentLabel(text.approved_at).replace("Today", "today")}. {size}.
        </span>
      </p>
    );
  }
  return (
    <p className="text-sm text-fg-muted">
      {!text.made_by ? "Yours" : text.kind === "letter" && text.tone ? `A draft ${inTone(text.tone)}` : "A draft"}, {size}.
    </p>
  );
}

/** A letter or an answer that's there: what to settle, the text itself, and approving it. */
export function TextView({
  applicationId,
  text,
  title,
  onNew,
  onOther,
  children,
}: {
  applicationId: string;
  text: WrittenText;
  /** Its heading. */
  title: ReactNode;
  /** Have another draft written. Left out for what only the person can write. */
  onNew?: () => void;
  /** Have one written that begins differently. */
  onOther?: () => void;
  /** Where to take it once it's approved. */
  children?: ReactNode;
}) {
  const panelId = useId();
  const actions = useText(applicationId, text.id);
  const isLetter = text.kind === "letter";
  const { edit, approve, goBack, remove } = actions;
  const [open, setOpen] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [undo, setUndo] = useUndoable<{ said: string; back: () => void }>();
  // Skills in a sentence that they've just said is true, and that their profile lacks.
  const [unlisted, setUnlisted] = useUndoable<string[]>();
  const addingSkills = useAddingSkills();
  const sentences = checkedSentences(text);
  const sentence = open === null ? undefined : sentences[open];
  const toSettle = countOpen(text);

  /** Offer to take a change back. One that was approved is kept, so it comes back approved. */
  function offerUndo(said: string) {
    setUnlisted(null);
    const { approved_at: approved, body } = text;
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
          if (decision === "remove") {
            offerUndo("That sentence is out.");
          } else {
            setUndo(null);
            setUnlisted(decision === "vouch" && sentence.skills.length ? sentence.skills : null);
          }
        },
      },
    );
  }

  function correct(word: string, meant: string) {
    if (!sentence) return;
    actions.correct.mutate(
      { sentence: sentence.text, word, meant },
      {
        onSuccess: (changed) => {
          setOpen(nextOpen(checkedSentences(changed), open ?? 0));
          offerUndo(`\u201c${word}\u201d is now \u201c${meant}\u201d.`);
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
    // A grid, because a note at the bottom of the screen makes no room for itself in one.
    <div className="grid grid-cols-1 gap-5">
      {/* On a phone, a long question needs the whole width. */}
      <header className={cn("flex items-start justify-between gap-x-4 gap-y-2", !isLetter && "max-sm:flex-col")}>
        <div className="min-w-0 space-y-1">
          {title}
          <Status text={text} />
        </div>
        {editing ? null : (
          <div className={cn("flex shrink-0 items-center gap-1", !isLetter && !text.approved_at && "max-sm:-ml-3")}>
            {!isLetter && text.approved_at ? <CopyButton text={text.body} /> : null}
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
            <TextMenu
              text={text}
              compareHref={isLetter ? compareHref(applicationId) : undefined}
              onNew={onNew}
              onOther={onOther}
              onGoBack={() => goBack.mutate(undefined, { onSuccess: settle })}
              onDelete={() => setDeleting(true)}
            />
          </div>
        )}
      </header>

      {editing ? (
        <TextEditor
          kind={text.kind}
          text={text.body}
          language={text.language}
          maxChars={text.max_chars}
          button="Save"
          hint={text.approved_at && !text.only_you ? "After a change it needs your approval again." : undefined}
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
          {isOneOfTwo(text) ? (
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg bg-surface px-4 py-3 text-sm text-fg ring-1 ring-line">
              <p className="min-w-0 flex-1 basis-60">There are two drafts. {tellApart(text)}</p>
              <ButtonLink href={compareHref(applicationId)} size="sm" variant="secondary">
                <Columns2 aria-hidden="true" />
                Compare them
              </ButtonLink>
            </div>
          ) : null}
          {toSettle ? (
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
              <p role="status" className="text-sm text-fg">
                {openLabel(text)}
              </p>
              <Button size="sm" variant="secondary" onClick={() => setOpen(nextOpen(sentences))}>
                {toSettle === 1 ? "Look at it" : "Go through them"}
              </Button>
            </div>
          ) : text.approved_at || text.only_you ? null : text.checked ? (
            <p role="status" className="flex items-start gap-1.5 text-sm text-fg-muted">
              <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
              Every sentence rests on the ad, your profile or your word. Click one to see on what.
            </p>
          ) : (
            <p role="status" className="text-sm text-fg-muted">
              The checks only know English, so go over this one yourself. Is everything in it true?
            </p>
          )}

          <MarkedText text={text} open={open} panelId={panelId} onOpen={setOpen}>
            {sentence ? (
              <SentencePanel
                // What's typed in it is about this sentence.
                key={`${open}-${sentence.text}`}
                id={panelId}
                sentence={sentence}
                actions={actions}
                onDecide={decide}
                onCorrect={correct}
                // No model gets to write what only they can know.
                onSayAgain={text.checked ? sayAgain : undefined}
                onClose={() => setOpen(null)}
              />
            ) : null}
          </MarkedText>
          <Legend text={text} />
          {text.advice.map((advice) => (
            <p key={advice} className="text-sm text-fg-muted">
              {advice}
            </p>
          ))}

          {text.approved_at ? (
            children
          ) : (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <Button
                  size={isLetter ? "md" : "sm"}
                  disabled={text.in_doubt > 0 || approve.isPending}
                  onClick={() => {
                    // Browsers only allow this right after a click.
                    if (!isLetter) void navigator.clipboard.writeText(text.body);
                    approve.mutate(undefined, { onSuccess: settle });
                  }}
                >
                  {approve.isPending ? (
                    <LoaderCircle className="animate-spin" aria-hidden="true" />
                  ) : (
                    <Check aria-hidden="true" />
                  )}
                  {isLetter ? "Approve" : "Approve and copy"}
                </Button>
                <p className="text-sm text-fg-muted">
                  {text.in_doubt
                    ? "First settle what's underlined."
                    : `It's true and you'd send it like this.${isLetter ? " Then you can download it." : ""}`}
                </p>
              </div>
              <Problem error={approve.error} />
            </div>
          )}
          <Problem error={goBack.error} />

          {text.steps.length ? (
            <details className="group">
              <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-sm text-fg-muted transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
                <ChevronRight className="size-4 transition-transform group-open:rotate-90" aria-hidden="true" />
                How it was written
              </summary>
              <div className="mt-4">
                <WritingSteps steps={text.steps} />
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
      {unlisted ? (
        <BottomNote
          action={unlisted.length === 1 ? "Add it" : "Add them"}
          onAction={() => {
            addingSkills.add(unlisted);
            setUnlisted(null);
          }}
          onClose={() => setUnlisted(null)}
        >
          <span className="text-fg">
            {joined(unlisted)} {unlisted.length === 1 ? "isn't" : "aren't"} on your profile yet.
          </span>
        </BottomNote>
      ) : null}
      {addingSkills.says}
      <ConfirmDialog
        open={deleting}
        onOpenChange={(next) => {
          setDeleting(next);
          if (!next) remove.reset();
        }}
        title={isLetter ? "Delete this letter?" : "Delete this question and your answer?"}
        description={text.before ? "Both versions of it go. There's no way to get them back." : "There's no way to get it back."}
        confirm="Delete"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() => remove.mutate()}
      />
    </div>
  );
}
