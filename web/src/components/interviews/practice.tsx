"use client";

import {
  ArrowRight,
  Check,
  ChevronDown,
  CornerDownRight,
  Keyboard,
  Mic,
  NotebookPen,
  RotateCcw,
  Square,
  Trash2,
  UserRound,
  Volume2,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { ModelButton } from "@/components/models/model-button";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/field";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { Problem } from "@/components/ui/problem";
import { PulseDot } from "@/components/ui/pulse-dot";
import { Segmented } from "@/components/ui/segmented";
import { useClientValue } from "@/components/ui/use-client-value";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { InterviewQuestion, Preparation, Try } from "@/lib/api/client";
import { useChangeInterviewQuestion, useForgetTry, useHear, usePractise } from "@/lib/api/interviews";
import { useAddStory } from "@/lib/api/stories";
import { momentLabel } from "@/lib/applications";
import { cn } from "@/lib/cn";
import { aloudLabel } from "@/lib/interviews";
import { MAX_STORY } from "@/lib/stories";

import { Outline } from "./outline";
import { OwnAnswer, Remarks } from "./remarks";
import { ListenBack, SayIt } from "./say-it";
import { canRecord, type Recorded } from "./use-recorder";

export type Way = "say" | "type";

const canSpeak = () => "speechSynthesis" in window;

/** The question in a voice, the way it comes on the day. */
function ReadItOut({ words }: { words: string }) {
  const able = useClientValue(canSpeak, false);
  const [speaking, setSpeaking] = useState(false);
  useOnLeave(() => {
    if (able) window.speechSynthesis.cancel();
    setSpeaking(false);
  });
  if (!able) return null;

  function toggle() {
    window.speechSynthesis.cancel();
    if (speaking) return setSpeaking(false);
    const said = new SpeechSynthesisUtterance(words);
    said.lang = "en-GB";
    // One that's on the device, so that the words stay there.
    const voices = window.speechSynthesis.getVoices().filter(({ lang, localService }) => localService && lang.startsWith("en"));
    said.voice = voices.find(({ lang }) => lang.startsWith("en-GB")) ?? voices[0] ?? null;
    said.onend = said.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(said);
  }

  return (
    <Button size="sm" variant="ghost" onClick={toggle}>
      {speaking ? <Square aria-hidden="true" /> : <Volume2 aria-hidden="true" />}
      {speaking ? "Stop" : "Read it out"}
    </Button>
  );
}

/** Folded away at first, because on the day it isn't there either. */
function WhatHelps({ question }: { question: InterviewQuestion }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const { outline, notes } = question;
  if (!outline.length && !notes) return null;
  return (
    <div>
      <Button size="sm" variant="ghost" className="-ml-3" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <ChevronDown className={cn("transition-transform", !open && "-rotate-90")} aria-hidden="true" />
        What helps
      </Button>
      <div id={id} hidden={!open} className="space-y-4 pt-3">
        {notes ? (
          <div className="space-y-1 text-sm leading-relaxed">
            <p className="font-medium text-fg">Your notes</p>
            <p className="whitespace-pre-line text-fg-muted [overflow-wrap:anywhere]">{notes}</p>
          </div>
        ) : null}
        <Outline points={outline} />
      </div>
    </div>
  );
}

/** What they've said to it before, the newest first. */
function Earlier({ applicationId, question, tries }: { applicationId: string; question: InterviewQuestion; tries: Try[] }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const forget = useForgetTry(applicationId, question);
  if (!tries.length) return null;
  return (
    <div>
      <Button size="sm" variant="ghost" className="-ml-3" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <ChevronDown className={cn("transition-transform", !open && "-rotate-90")} aria-hidden="true" />
        {tries.length === 1 ? "Your earlier answer" : `Your ${tries.length} earlier answers`}
      </Button>
      <ul id={id} hidden={!open} className="divide-y divide-line">
        {tries.toReversed().map((each) => (
          <li key={each.id} className="space-y-4 py-5">
            <div className="flex items-start justify-between gap-3 text-xs text-fg-muted">
              <p className="min-w-0 [overflow-wrap:anywhere]">
                {momentLabel(each.created_at)}
                {each.asked === question.question ? null : <>: &ldquo;{each.asked}&rdquo;</>}
              </p>
              <button
                type="button"
                disabled={forget.isPending}
                onClick={() => forget.mutate(each.id)}
                className="grid size-7 shrink-0 place-items-center rounded-md hover:bg-line/60 hover:text-fg"
              >
                <Trash2 className="size-4" aria-hidden="true" />
                <span className="sr-only">Delete this answer</span>
              </button>
            </div>
            <OwnAnswer said={each} />
            <Remarks remarks={each.remarks} />
          </li>
        ))}
      </ul>
      <Problem error={forget.error} />
    </div>
  );
}

/** One question: hear it, answer it, and see what to make of the answer. */
export function Practice({
  applicationId,
  question,
  preparation,
  place,
  way,
  onWay,
  language,
  onLanguage,
  next,
  onNext,
}: {
  applicationId: string;
  question: InterviewQuestion;
  preparation: Preparation;
  /** "2 of 5" */
  place: string | null;
  way: Way;
  onWay: (way: Way) => void;
  language: string;
  onLanguage: (language: string) => void;
  /** What the button says that goes on. */
  next: string;
  onNext: () => void;
}) {
  const id = useId();
  const inDemo = useInDemo();
  const heading = useRef<HTMLHeadingElement>(null);
  const verdict = useRef<HTMLHeadingElement>(null);
  const able = useClientValue(canRecord, false);
  const speaks = preparation.can_hear && able && way === "say";

  // The question itself, or the one that came after the last answer.
  const [asked, setAsked] = useState(question.question);
  const [recorded, setRecorded] = useState<Recorded | null>(null);
  // What they typed, or null for the words as they were heard.
  const [typed, setTyped] = useState<string | null>(null);
  const hear = useHear(question.id);
  const practise = usePractise(applicationId, question);
  const change = useChangeInterviewQuestion(applicationId, question);
  const [noted, flashNoted] = useSavedFlash(2_500);
  const addStory = useAddStory();

  const said = practise.data;
  // An answer to what comes after the question is only half of the story. Once it's kept, the
  // question has nothing more to keep.
  const canKeep =
    said?.asked === question.question &&
    said.answer.length <= MAX_STORY &&
    (question.story !== null || addStory.isSuccess);
  const heard = hear.data;
  const words = typed ?? heard?.text ?? "";
  const earlier = question.tries.filter((each) => each.id !== said?.id);
  const { practice_left: left } = preparation;

  useEffect(() => heading.current?.focus({ preventScroll: true }), [asked]);
  useEffect(() => {
    if (said) verdict.current?.focus({ preventScroll: true });
  }, [said]);

  function again(question = asked) {
    addStory.reset();
    practise.reset();
    hear.reset();
    setRecorded(null);
    setTyped(null);
    setAsked(question);
  }

  function handIn() {
    if (!words.trim() || practise.isPending) return;
    practise.mutate({ answer: words.trim(), seconds: speaks && heard ? heard.seconds : null, asked });
  }

  function takeDown(answer: string) {
    const notes = [question.notes, answer].filter(Boolean).join("\n\n").slice(0, 4_000);
    change.mutate({ notes }, { onSuccess: flashNoted });
  }

  return (
    <div className="space-y-8">
      {/* On a phone the red lines end where the screen does. */}
      <div className="max-md:-mx-5 max-md:overflow-x-clip max-md:px-5">
        <div className="relative isolate rounded-xl bg-surface/50 p-6 md:p-8">
          <HairlineFrame close short />
          <div className="space-y-4">
            <p className="flex items-center justify-between gap-4 text-xs text-fg-muted">
              <span>{asked === question.question ? "They ask" : "And then they ask"}</span>
              {place ? <span className="font-mono">{place}</span> : null}
            </p>
            <h2
              ref={heading}
              tabIndex={-1}
              className="text-xl font-semibold leading-snug tracking-tight text-fg outline-none [overflow-wrap:anywhere] md:text-2xl"
            >
              {asked}
            </h2>
            <div className="-ml-3">
              <ReadItOut words={asked} />
            </div>
          </div>
        </div>
      </div>

      {said ? (
        <Card aria-labelledby={`${id}-said`} className="space-y-6">
          <h3 ref={verdict} id={`${id}-said`} tabIndex={-1} className="text-lg font-semibold text-fg outline-none">
            Your answer, as they&apos;d hear it
          </h3>
          <OwnAnswer said={said} />
          <Remarks remarks={said.remarks} />
          {said.next_question ? (
            <div className="space-y-3 border-t border-line pt-5">
              <p className="text-sm leading-relaxed text-fg-muted">
                They might go on with: <span className="text-fg">&ldquo;{said.next_question}&rdquo;</span>
              </p>
              <Button size="sm" variant="secondary" onClick={() => again(said.next_question!)}>
                <CornerDownRight aria-hidden="true" />
                Answer that one too
              </Button>
            </div>
          ) : null}
          <div className="flex flex-wrap items-center gap-2 border-t border-line pt-5">
            <Button onClick={onNext}>
              {next}
              <ArrowRight aria-hidden="true" />
            </Button>
            <Button variant="secondary" onClick={() => again()}>
              <RotateCcw aria-hidden="true" />
              Answer again
            </Button>
            <Button variant="ghost" disabled={noted || change.isPending} onClick={() => takeDown(said.answer)}>
              {noted ? <Check className="text-success" aria-hidden="true" /> : <NotebookPen aria-hidden="true" />}
              {noted ? "In your notes" : "Put it in my notes"}
            </Button>
            {canKeep ? (
              <Button
                variant="ghost"
                disabled={addStory.isPending || addStory.isSuccess}
                onClick={() => question.story && addStory.mutate({ topic: question.story, text: said.answer })}
              >
                {addStory.isSuccess ? <Check className="text-success" aria-hidden="true" /> : <UserRound aria-hidden="true" />}
                {addStory.isSuccess ? "On your profile" : "Keep it on my profile"}
              </Button>
            ) : null}
            <Button
              variant="ghost"
              aria-pressed={question.ready}
              onClick={() => change.mutate({ ready: !question.ready })}
            >
              <Check className={question.ready ? "text-success" : undefined} aria-hidden="true" />
              {question.ready ? "Ready for this one" : "I'm ready for this one"}
            </Button>
          </div>
          {canKeep ? (
            <p className="text-xs leading-relaxed text-fg-muted">
              On your profile it goes under{" "}
              <Link href="/profile#stories" className="font-medium text-accent-text underline-offset-4 hover:underline">
                More about you
              </Link>
              . It helps with this question in other interviews, and in forms.
            </p>
          ) : null}
          <Problem error={change.error ?? addStory.error} />
          {said.made_by ? (
            <p className="text-xs text-fg-muted">
              Rules and <span className="font-mono">{said.made_by}</span> looked at it. You know best what fits.
            </p>
          ) : null}
        </Card>
      ) : (
        <section aria-label="Your answer" className="space-y-5">
          {preparation.can_hear && able ? (
            <Segmented
              name={`${id}-way`}
              label="How to answer"
              value={way}
              onChange={(value) => {
                hear.reset();
                setRecorded(null);
                onWay(value);
              }}
              options={[
                { value: "say", label: "Say it", icon: <Mic aria-hidden="true" /> },
                { value: "type", label: "Type it", icon: <Keyboard aria-hidden="true" /> },
              ]}
            />
          ) : null}
          {speaks && !heard ? (
            <SayIt
              writing={hear.isPending}
              language={language}
              onLanguage={onLanguage}
              onSaid={(recorded) => {
                setRecorded(recorded);
                setTyped(null);
                hear.mutate({ recording: recorded.recording, language });
              }}
            />
          ) : practise.isPending ? (
            <p role="status" className="flex items-start gap-2 py-6 text-sm text-fg-muted">
              <PulseDot className="relative mt-1.5 size-2" />
              {inDemo ? "Looking at your answer." : "Looking at your answer, the way someone across the table would."}
            </p>
          ) : (
            <div className="space-y-3">
              <label htmlFor={id} className="block text-sm font-medium text-fg">
                {speaks ? "What we heard. Put right what isn't what you said." : "Write it the way you'd say it"}
              </label>
              <Textarea
                id={id}
                rows={6}
                maxLength={8_000}
                className="field-sizing-content"
                value={words}
                onChange={(event) => setTyped(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) handIn();
                }}
              />
              <div className="flex flex-wrap items-center gap-2">
                <Button disabled={!words.trim() || left === 0} onClick={handIn}>
                  Get feedback
                </Button>
                {speaks ? (
                  <Button variant="secondary" onClick={() => again()}>
                    <Mic aria-hidden="true" />
                    Say it again
                  </Button>
                ) : null}
                {speaks && recorded ? <ListenBack recording={recorded.recording}>Listen to it</ListenBack> : null}
                <ModelButton kind="interview" />
                <p className="ml-auto text-xs text-fg-muted">{speaks ? null : aloudLabel(words)}</p>
              </div>
            </div>
          )}
          <Problem error={hear.error ?? practise.error} />
          {left <= 5 ? (
            <p className="text-xs text-fg-muted">
              {left
                ? `We can look at ${left} more ${left === 1 ? "answer" : "answers"} today.`
                : "That's all the feedback for today. Tomorrow there's more."}
            </p>
          ) : null}
        </section>
      )}

      <div className="space-y-3">
        <WhatHelps question={question} />
        <Earlier applicationId={applicationId} question={question} tries={earlier} />
      </div>
    </div>
  );
}
