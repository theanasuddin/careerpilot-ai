"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Check, ChevronDown, Ellipsis, LoaderCircle, Mic, Sparkles } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Input } from "@/components/ui/field";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { Problem } from "@/components/ui/problem";
import type { InterviewQuestion } from "@/lib/api/client";
import { useChangeInterviewQuestion, useOneWayToSayIt, useRemoveInterviewQuestion } from "@/lib/api/interviews";
import { cn } from "@/lib/cn";
import { practiceHref, practisedLabel, saysAll } from "@/lib/interviews";

import { OneWay } from "./one-way";
import { Outline } from "./outline";
import { OwnNotes, useOwnNotes } from "./own-notes";

/** Why it's likely to come up: a line of the ad, or a word from us. */
function Why({ why, className }: { why: NonNullable<InterviewQuestion["why"]>; className?: string }) {
  return (
    <span className={cn("text-xs leading-relaxed text-fg-muted [overflow-wrap:anywhere]", className)}>
      {why.where ? (
        <>
          {why.where}: &ldquo;{why.text}&rdquo;
        </>
      ) : (
        why.text
      )}
    </span>
  );
}

function OtherWords({
  question,
  pending,
  onSave,
  onCancel,
}: {
  question: string;
  pending: boolean;
  onSave: (question: string) => void;
  onCancel: () => void;
}) {
  const [words, setWords] = useState(question);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (words.trim().length > 1) onSave(words.trim());
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap gap-2">
      <Input
        aria-label="The question"
        value={words}
        maxLength={500}
        autoFocus
        className="flex-1 basis-60"
        onChange={(event) => setWords(event.target.value)}
      />
      <Button type="submit" size="sm" className="h-auto" disabled={pending || words.trim().length < 2}>
        Save
      </Button>
      <Button size="sm" variant="ghost" className="h-auto" onClick={onCancel}>
        Cancel
      </Button>
    </form>
  );
}

function Detail({ applicationId, question }: { applicationId: string; question: InterviewQuestion }) {
  const { id, topic, outline, then_ask: thenAsk, ready, asked, can_practise: canPractise } = question;
  const notes = useOwnNotes(applicationId, question);
  const change = useChangeInterviewQuestion(applicationId, question);
  const remove = useRemoveInterviewQuestion(applicationId);
  const example = useOneWayToSayIt(id);
  const [rewording, setRewording] = useState(false);

  return (
    <div className="space-y-5 pb-6 pt-1">
      {rewording ? (
        <OtherWords
          question={question.question}
          pending={change.isPending}
          onSave={(words) => change.mutate({ question: words }, { onSuccess: () => setRewording(false) })}
          onCancel={() => setRewording(false)}
        />
      ) : null}
      {outline.length ? <Outline points={outline} /> : null}
      {thenAsk ? (
        <p className="text-sm leading-relaxed text-fg-muted">
          They may go on with: <span className="text-fg">&ldquo;{thenAsk}&rdquo;</span>
        </p>
      ) : null}
      <OwnNotes notes={notes} />
      <OneWay example={example} onTake={notes.add} />
      <div className="flex flex-wrap items-center gap-2">
        {canPractise ? (
          <>
            <ButtonLink href={practiceHref(applicationId, id)} size="sm" variant="secondary">
              <Mic aria-hidden="true" />
              Practise this one
            </ButtonLink>
            {example.data ? null : (
              <Button size="sm" variant="secondary" disabled={example.isPending} onClick={() => example.mutate()}>
                {example.isPending ? (
                  <LoaderCircle className="animate-spin" aria-hidden="true" />
                ) : (
                  <Sparkles aria-hidden="true" />
                )}
                One way to say it
              </Button>
            )}
          </>
        ) : null}
        <Button size="sm" variant="ghost" aria-pressed={ready} onClick={() => change.mutate({ ready: !ready })}>
          <Check className={ready ? "text-success" : undefined} aria-hidden="true" />
          {ready ? "Ready for this one" : "I'm ready for this one"}
        </Button>
        <DropdownMenu.Root modal={false}>
          <DropdownMenu.Trigger
            aria-label="More for this question"
            title="More"
            className="ml-auto grid size-8 place-items-center rounded-md text-fg-muted transition-colors hover:bg-line/60 hover:text-fg data-[state=open]:bg-line/60 data-[state=open]:text-fg"
          >
            <Ellipsis className="size-4" aria-hidden="true" />
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content align="end" sideOffset={4} className={menuContentClasses}>
              <DropdownMenu.Item className={menuItemClasses} onSelect={() => change.mutate({ asked: !asked })}>
                {asked ? "They didn't ask this" : "They asked me this"}
              </DropdownMenu.Item>
              {topic === "own" ? (
                <DropdownMenu.Item className={menuItemClasses} onSelect={() => setRewording(true)}>
                  Change the question
                </DropdownMenu.Item>
              ) : null}
              <DropdownMenu.Item className={menuItemClasses} onSelect={() => remove.mutate(id)}>
                Remove
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
      <Problem error={example.error ?? change.error ?? remove.error} />
    </div>
  );
}

/** A question that opens. Closed, it says why it may come up and how far they are with it. */
export function QuestionRow({ applicationId, question }: { applicationId: string; question: InterviewQuestion }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const { ready, asked, tries } = question;
  // Closed, there's only room for the beginning of it.
  const line = open ? question.why?.text : question.why?.text.slice(0, 90);
  const why = line && !saysAll(question.question, line) ? question.why : null;
  return (
    <li>
      <h4>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen(!open)}
          className="group flex w-full items-start gap-3 py-3.5 text-left"
        >
          <ChevronDown
            className={cn(
              "mt-0.5 size-4 shrink-0 text-fg-muted transition-transform group-hover:text-fg",
              !open && "-rotate-90",
            )}
            aria-hidden="true"
          />
          <span className="min-w-0 flex-1 space-y-1">
            <span className="block text-sm font-medium leading-snug text-fg [overflow-wrap:anywhere]">
              {question.question}
            </span>
            {why ? <Why why={why} className={open ? "block" : "line-clamp-1"} /> : null}
          </span>
          <span className="flex shrink-0 flex-wrap justify-end gap-1.5 max-sm:flex-col max-sm:items-end">
            {asked ? <Chip>Asked</Chip> : null}
            {ready ? (
              <Chip tone="success">
                <Check className="size-3" aria-hidden="true" />
                Ready
              </Chip>
            ) : tries.length ? (
              <Chip>{practisedLabel(tries.length)}</Chip>
            ) : null}
          </span>
        </button>
      </h4>
      <div id={id} hidden={!open} className="pl-7">
        {open ? <Detail applicationId={applicationId} question={question} /> : null}
      </div>
    </li>
  );
}
