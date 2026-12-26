"use client";

import { ArrowUp, LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState, type ClipboardEvent, type KeyboardEvent } from "react";

import { ModelButton } from "@/components/models/model-button";
import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { Problem } from "@/components/ui/problem";
import { addJobHref, copiedIn } from "@/lib/adding";
import { countOf, nextDay, timeLabel } from "@/lib/agent";
import { useAgent } from "@/lib/api/agent";
import { carry } from "@/lib/arrivals";
import { cn } from "@/lib/cn";

const SHORTEST = 3;
const LONGEST = 1_000;

/** Whoever pastes a whole ad wants to know about its job, and the agent only knows jobs that are
 * in. */
function TooLong({ paste, onLeave }: { paste: ReturnType<typeof copiedIn>; onLeave: () => void }) {
  const router = useRouter();
  return (
    <div role="status" className="flex flex-wrap items-center gap-x-4 gap-y-2 pt-3">
      <CheckNote className="text-sm!">
        That&apos;s too long for a question. If it&apos;s a job ad, add it as a job first and ask about it then. A link
        to it fits in here.
      </CheckNote>
      <Button
        variant="secondary"
        size="sm"
        onClick={() => {
          carry({ kind: "text", ...paste });
          onLeave();
          router.push(addJobHref());
        }}
      >
        Add it as a job
      </Button>
    </div>
  );
}

function Left() {
  const { data: agent } = useAgent();
  if (!agent) return null;
  if (!agent.runs_left) {
    return (
      <>
        You&apos;ve used today&apos;s {agent.runs_a_day} questions. You get {agent.runs_a_day} more at{" "}
        {timeLabel(nextDay())}.
      </>
    );
  }
  return (
    <>
      {countOf(agent.runs_left, "question")} left today
    </>
  );
}

/** Where someone types what the agent should do. Enter sends it, and Shift with Enter starts a
 * new line. */
export function GoalBox({
  label,
  placeholder,
  button,
  pending,
  error,
  framed = false,
  onSend,
}: {
  label: string;
  placeholder: string;
  button: string;
  pending: boolean;
  error: unknown;
  /** With the portfolio's red lines around it, for the box that a page is about. */
  framed?: boolean;
  /** Resolves to whether the agent took it. */
  onSend: (goal: string) => Promise<boolean>;
}) {
  const id = useId();
  const [draft, setDraft] = useState("");
  const [tooLong, setTooLong] = useState<ReturnType<typeof copiedIn> | null>(null);
  const { data: agent } = useAgent();
  const goal = draft.trim();
  const ready = goal.length >= SHORTEST && !pending && agent?.runs_left !== 0;

  async function send() {
    if (ready && (await onSend(goal))) setDraft("");
  }

  function onPaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    const paste = copiedIn(event.clipboardData);
    const { value, selectionStart, selectionEnd } = event.currentTarget;
    const fits = value.length - (selectionEnd - selectionStart) + paste.text.length <= LONGEST;
    // The browser would put in as much as fits, and nobody would notice that the end is missing.
    if (!fits) event.preventDefault();
    setTooLong(fits ? null : paste);
  }

  function onKeyDown(event: KeyboardEvent) {
    // Enter also ends a word that's being composed, in Japanese for example.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    void send();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
      className="space-y-2"
    >
      <div className="relative">
        {framed ? (
          <div className="max-sm:hidden">
            <HairlineFrame />
          </div>
        ) : null}
        <div className="relative rounded-xl border border-field bg-input shadow-sm transition-colors focus-within:border-hue focus-within:ring-2 focus-within:ring-hue/30 hover:border-fg-muted hover:focus-within:border-hue">
          <label htmlFor={id} className={cn(framed ? "sr-only" : "block px-4 pt-3 text-sm font-medium text-fg")}>
            {label}
          </label>
          <textarea
            id={id}
            value={draft}
            onChange={(event) => {
              setDraft(event.target.value);
              setTooLong(null);
            }}
            onPaste={onPaste}
            onKeyDown={onKeyDown}
            placeholder={placeholder}
            maxLength={LONGEST}
            rows={framed ? 2 : 1}
            enterKeyHint="send"
            aria-describedby={`${id}-left`}
            className={cn(
              "block max-h-60 w-full resize-none bg-transparent px-4 text-fg outline-none field-sizing-content placeholder:text-fg-muted",
              framed ? "min-h-20 pt-4 text-base leading-relaxed" : "min-h-10 pt-1.5 text-sm leading-relaxed",
            )}
          />
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 pb-2.5 pl-4 pr-2.5 pt-1">
            <p id={`${id}-left`} className="min-w-0 grow basis-32 text-xs text-fg-muted">
              <Left />
            </p>
            {/* With a long name, these two go on a line of their own. */}
            <div className="ml-auto flex min-w-0 max-w-full items-center gap-2">
              <ModelButton kind="agent" />
              <Button type="submit" size="sm" disabled={!ready}>
                {pending ? (
                  <LoaderCircle className="animate-spin" aria-hidden="true" />
                ) : (
                  <ArrowUp aria-hidden="true" />
                )}
                {button}
              </Button>
            </div>
          </div>
        </div>
      </div>
      {tooLong ? <TooLong paste={tooLong} onLeave={() => setTooLong(null)} /> : null}
      <Problem error={error} />
    </form>
  );
}
