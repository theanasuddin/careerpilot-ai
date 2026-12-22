"use client";

import { Check, LoaderCircle, Pencil } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Field, FieldError, Input } from "@/components/ui/field";
import { useChangeApplication } from "@/lib/api/applications";
import type { Application, NextStep } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { dayLabel, daysUntil, followUpDay, type OpenStage } from "@/lib/applications";
import { cn } from "@/lib/cn";

const LIKE: Record<OpenStage, string> = {
  saved: "Send the application",
  applied: "Ask how it's going",
  interview: "Interview with the team lead",
  offer: "Answer the offer",
};

function StepForm({
  stage,
  next,
  pending,
  onSave,
  onCancel,
}: {
  stage: OpenStage;
  next: NextStep | null;
  pending: boolean;
  onSave: (next: NextStep) => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const [text, setText] = useState(next?.text ?? "");
  const [on, setOn] = useState(next?.on ?? "");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) onSave({ text: text.trim(), on: on || null });
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_10.5rem] xl:grid-cols-1">
        <Field id={`${id}-text`} label="What">
          <Input
            id={`${id}-text`}
            value={text}
            maxLength={160}
            placeholder={LIKE[stage]}
            onChange={(event) => setText(event.target.value)}
          />
        </Field>
        <Field id={`${id}-on`} label="When" optional>
          <Input id={`${id}-on`} type="date" value={on} onChange={(event) => setOn(event.target.value)} />
        </Field>
      </div>
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={!text.trim() || pending}>
          {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
        {onCancel ? (
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        ) : null}
      </div>
    </form>
  );
}

/** The one thing to do next, so nothing gets forgotten. */
export function NextStepCard({ application }: { application: Application }) {
  const titleId = useId();
  const change = useChangeApplication();
  const [editing, setEditing] = useState(false);
  const { id, stage, next } = application;
  if (stage === "closed") return null;

  const save = (step: NextStep | null) =>
    change.mutate({ id, next: step }, { onSuccess: () => setEditing(false) });
  const days = next?.on ? daysUntil(next.on) : null;
  const followUp = followUpDay(new Date());

  return (
    <Card aria-labelledby={titleId}>
      <CardHeader title="Next step" id={titleId} />
      {next && !editing ? (
        <div className="space-y-4">
          <div className="space-y-1">
            <p className="font-medium text-fg [overflow-wrap:anywhere]">{next.text}</p>
            {next.on ? (
              <p className={cn("text-sm", days! < 0 ? "text-warning" : "text-fg-muted")}>
                {dayLabel(next.on)}
                {days! < -1 ? `, ${-days!} days ago` : days! > 1 ? `, in ${days} days` : null}
              </p>
            ) : null}
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" disabled={change.isPending} onClick={() => save(null)}>
              <Check aria-hidden="true" />
              Done
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
              <Pencil aria-hidden="true" />
              Change
            </Button>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <StepForm
            // A step that was just done leaves an empty form behind.
            key={editing ? "change" : "new"}
            stage={stage}
            next={next}
            pending={change.isPending}
            onSave={save}
            onCancel={editing ? () => setEditing(false) : undefined}
          />
          {stage === "applied" && !next ? (
            <p className="text-sm text-fg-muted">
              Or{" "}
              <button
                type="button"
                disabled={change.isPending}
                onClick={() => save({ text: LIKE.applied, on: followUp })}
                className="font-medium text-accent-text underline-offset-4 hover:underline"
              >
                plan to ask how it&apos;s going on {dayLabel(followUp)}
              </button>
              .
            </p>
          ) : null}
        </div>
      )}
      <FieldError>{messageOf(change.error)}</FieldError>
    </Card>
  );
}
