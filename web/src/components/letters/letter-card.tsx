"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState, type RefObject } from "react";
import { flushSync } from "react-dom";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import type { ApplicationDetail, LetterInput, WrittenText, WrittenTexts } from "@/lib/api/client";
import { useSaveOwnLetter, useTexts, useWriteLetter } from "@/lib/api/texts";
import { goTo } from "@/lib/go-to";
import { otherOpening, recordedTones } from "@/lib/writing";

import { BeingWritten, BetterWriter, Recording, WritingProblem } from "./being-written";
import { Exports } from "./exports";
import { LetterForm } from "./letter-form";
import { LetterInDemo } from "./letter-in-demo";
import { TextEditor } from "./text-editor";
import { TextView } from "./text-view";

type Mode = "letter" | "new" | "own";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** What to ask for when the next draft should be like this letter. */
function like({ own_words, short, tone, opens }: WrittenText): LetterInput {
  return { own_words, short, tone, opens: opens ?? "them", two: false };
}

function Letters({
  application,
  texts,
  titleId,
  card,
}: {
  application: ApplicationDetail;
  texts: WrittenTexts;
  titleId: string;
  card: RefObject<HTMLElement | null>;
}) {
  const inDemo = useInDemo();
  const write = useWriteLetter(application.id);
  const own = useSaveOwnLetter(application.id);
  const [mode, setMode] = useState<Mode>("letter");
  const top = useRef<HTMLHeadingElement>(null);
  const pressed = useRef(false);
  const { letter, can_write: canWrite, recorded } = texts;
  const there = letter && letter.body ? letter : null;
  const sent = application.stage !== "saved";
  const writing = letter?.status === "writing";

  // The steps take the place of the button, and the letter takes the place of the steps. Whoever
  // pressed it goes along, unless they have gone somewhere else in the meantime.
  useEffect(() => {
    if (!pressed.current) return;
    if (writing) {
      goTo(top.current, { section: card.current });
    } else {
      pressed.current = false;
      if (document.activeElement === document.body) top.current?.focus({ preventScroll: true });
    }
  }, [writing, card]);

  function start(wanted: LetterInput) {
    pressed.current = true;
    write.mutate(wanted, {
      onSuccess: () => setMode("letter"),
      onError: () => {
        pressed.current = false;
      },
    });
  }

  /** The form is a lot shorter than a letter, so what they see would be further down the page. */
  function startNew() {
    flushSync(() => setMode("new"));
    goTo(card.current?.querySelector<HTMLElement>("textarea, button"), { section: card.current });
  }

  const heading = (
    <h2 id={titleId} ref={top} tabIndex={-1} className="text-lg font-semibold leading-tight text-fg outline-none">
      Cover letter
    </h2>
  );
  if (letter?.status === "writing") return <BeingWritten text={letter} title={heading} recorded={inDemo} />;

  if (mode === "own") {
    return (
      <>
        <CardHeader id={titleId} title="Your own letter" description="It gets the same two checks as a draft." />
        <TextEditor
          kind="letter"
          button="Check it"
          pending={own.isPending}
          error={own.error}
          onSave={(body) => own.mutate(body, { onSuccess: () => setMode("letter") })}
          onCancel={() => setMode("letter")}
        />
      </>
    );
  }

  // It's too late for a draft to be the first thing they see.
  if (!letter && sent && mode === "letter") {
    return (
      <>
        <CardHeader
          id={titleId}
          title="Cover letter"
          description="If you sent one, keep a copy here. It's good to have when they call."
        />
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => setMode("own")}>
            Paste the one you sent
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setMode("new")}>
            Write a draft
          </Button>
        </div>
      </>
    );
  }

  const wanted = write.variables;
  // The first of two came through, and then every model was busy.
  const isHalf = Boolean(wanted?.two && there?.made_by && there.tone === wanted.tone && there.opens === wanted.opens);
  const other = there?.made_by ? { ...like(there), opens: otherOpening(there) } : null;
  const problem = letter ? (
    <WritingProblem
      text={letter}
      isHalf={isHalf}
      pending={write.isPending}
      onRetry={() => start((isHalf ? other : wanted) ?? other ?? like(letter))}
    />
  ) : null;

  if (there && mode === "letter") {
    const recordedHere = recorded?.application_id === application.id ? recorded : null;
    const canHaveOther = inDemo
      ? recordedHere?.takes.some(({ tone, opens }) => tone === other?.tone && opens === other.opens)
      : canWrite && texts.letters_left > 0;
    return (
      <div className="space-y-5">
        <TextView
          key={there.id}
          applicationId={application.id}
          text={there}
          title={heading}
          onNew={startNew}
          onOther={other && canHaveOther ? () => start(other) : undefined}
        >
          <Exports applicationId={application.id} letter={there} />
        </TextView>
        {problem}
        <Problem error={write.error} />
        {texts.better_writer && !there.approved_at && !there.problem ? (
          <BetterWriter onNew={startNew} />
        ) : null}
        {/* The one that came of it shows its steps itself. */}
        {recordedHere && !there.made_by && !there.problem ? (
          <Recording
            pending={write.isPending}
            onWatch={() =>
              start({ own_words: null, short: false, tone: texts.usual_tone, opens: "them", two: false })
            }
            onPickTone={recordedTones(recordedHere).length > 1 ? startNew : undefined}
          />
        ) : null}
      </div>
    );
  }

  return (
    <>
      <CardHeader
        id={titleId}
        title={there ? "A new draft" : "Cover letter"}
        description={
          there
            ? "The letter you have stays until the new one is done, and you can switch back after that."
            : "Four short paragraphs about what you've done, and what it has to do with this job."
        }
      />
      <div className="space-y-5">
        {there ? null : problem}
        {canWrite && inDemo ? (
          <LetterInDemo
            applicationId={application.id}
            texts={texts}
            starting={write.isPending}
            error={write.error}
            onWatch={start}
            onOwn={() => setMode("own")}
            onCancel={there || sent ? () => setMode("letter") : undefined}
          />
        ) : canWrite ? (
          <LetterForm
            texts={texts}
            language={application.job.language}
            starting={write.isPending}
            error={write.error}
            onWrite={start}
            onOwn={() => setMode("own")}
            onCancel={there || sent ? () => setMode("letter") : undefined}
          />
        ) : (
          <p className="text-sm leading-relaxed text-fg-muted">
            Your profile has no work or projects to write about yet.{" "}
            <Link href="/documents" className={linkClasses}>
              Upload your CV
            </Link>{" "}
            or{" "}
            <Link href="/profile" className={linkClasses}>
              add them yourself
            </Link>
            .
          </p>
        )}
      </div>
    </>
  );
}

/** The cover letter for one application, from an empty page to one that's ready to send. */
export function LetterCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  const card = useRef<HTMLElement>(null);
  const { data: texts, error, refetch } = useTexts(application.id);
  // Before the letter is there, the page is too short to bring it to the top.
  useScrollToHash(texts !== undefined);
  return (
    <Card ref={card} id="letter" aria-labelledby={titleId} className="scroll-mt-24">
      {texts ? (
        <Letters application={application} texts={texts} titleId={titleId} card={card} />
      ) : (
        <>
          <CardHeader id={titleId} title="Cover letter" />
          {error ? <LoadError error={error} onRetry={() => void refetch()} /> : <Skeleton className="h-40 rounded-lg" />}
        </>
      )}
    </Card>
  );
}
