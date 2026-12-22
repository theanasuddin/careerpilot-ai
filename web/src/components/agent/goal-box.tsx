"use client";

import { ArrowUp, LoaderCircle } from "lucide-react";
import { useId, useState, type KeyboardEvent } from "react";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { countOf, nextDay, timeLabel } from "@/lib/agent";
import { useAgent } from "@/lib/api/agent";
import { messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";

const SHORTEST = 3;
const LONGEST = 500;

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
  const { data: agent } = useAgent();
  const goal = draft.trim();
  const ready = goal.length >= SHORTEST && !pending && agent?.runs_left !== 0;

  async function send() {
    if (ready && (await onSend(goal))) setDraft("");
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
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            placeholder={placeholder}
            maxLength={LONGEST}
            rows={framed ? 2 : 1}
            enterKeyHint="send"
            aria-describedby={`${id}-left`}
            className={cn(
              "block max-h-60 w-full resize-none bg-transparent px-4 text-fg outline-none field-sizing-content placeholder:text-fg-muted/80",
              framed ? "min-h-20 pt-4 text-base leading-relaxed" : "min-h-10 pt-1.5 text-sm leading-relaxed",
            )}
          />
          <div className="flex items-center justify-between gap-4 pb-2.5 pl-4 pr-2.5 pt-1">
            <p id={`${id}-left`} className="text-xs text-fg-muted">
              <Left />
            </p>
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
      <FieldError>{messageOf(error)}</FieldError>
    </form>
  );
}
