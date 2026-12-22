"use client";

import { EyeOff, ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { FieldError } from "@/components/ui/field";
import type { Job, JobSummary } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useFeedback, useMe, useSavePreferences } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { REASONS, type Reason, type Verdict } from "@/lib/match";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

const ICONS = { good: ThumbsUp, bad: ThumbsDown };
const LABELS: Record<Verdict, string> = { good: "Good match", bad: "Not for me" };

/** Two small buttons for a job in a list. They sit on top of the link that covers the card. */
export function FeedbackIcons({
  job,
  feedback,
}: {
  job: JobSummary;
  feedback: ReturnType<typeof useFeedback>;
}) {
  return (
    <div className="relative z-10 -my-1.5 -mr-2 flex">
      {(["good", "bad"] as const).map((verdict) => {
        const Icon = ICONS[verdict];
        const chosen = job.feedback === verdict;
        return (
          <button
            key={verdict}
            type="button"
            aria-pressed={chosen}
            aria-label={`${LABELS[verdict]}: ${job.title}`}
            title={LABELS[verdict]}
            disabled={feedback.isPending}
            onClick={() => feedback.mutate(chosen ? null : { verdict, reasons: [] })}
            className={cn(
              "grid size-8 place-items-center rounded-md transition-colors hover:bg-line/60 hover:text-fg",
              chosen ? "text-fg" : "text-fg-muted",
            )}
          >
            <Icon className={cn("size-4", chosen && "fill-current")} aria-hidden="true" />
          </button>
        );
      })}
    </div>
  );
}

/** Where to go when many jobs miss for the same reason. */
const PLACES_TO_FIX: Partial<Record<Reason, { href: string; label: string }>> = {
  work: { href: "/settings#preferences", label: "job titles" },
  level: { href: "/settings#preferences", label: "level" },
  skills: { href: "/profile#skills", label: "skills" },
  language: { href: "/profile#languages", label: "languages" },
  place: { href: "/settings#preferences", label: "places" },
};

function SkipEmployer({ name }: { name: string }) {
  const me = useMe();
  const save = useSavePreferences();
  const preferences = me.data?.preferences;
  if (!preferences) return null;
  const skipped = preferences.excluded_companies.includes(name);
  return (
    <div className="space-y-1">
      {skipped ? (
        <p className="text-xs text-fg-muted">
          Jobs from {name} stay out of your lists now. You can{" "}
          <Link href="/settings#preferences" className={linkClasses}>
            change that in Settings
          </Link>
          .
        </p>
      ) : (
        <Button
          variant="secondary"
          size="sm"
          disabled={save.isPending}
          onClick={() =>
            save.mutate({ ...preferences, excluded_companies: [...preferences.excluded_companies, name] })
          }
        >
          <EyeOff aria-hidden="true" />
          Skip every job from {name}
        </Button>
      )}
      <FieldError>{messageOf(save.error)}</FieldError>
    </div>
  );
}

/** Why a job isn't a match. Every reason leads to something that can be done about it. */
export function Reasons({
  job,
  chosen,
  onChange,
}: {
  job: JobSummary;
  chosen: Reason[];
  onChange: (reasons: Reason[]) => void;
}) {
  const fixes = chosen.flatMap((reason) => PLACES_TO_FIX[reason] ?? []);
  return (
    <fieldset className="space-y-2.5">
      <legend className="mb-2 text-xs text-fg-muted">What&apos;s wrong with it? You can skip this.</legend>
      <div className="flex flex-wrap gap-1.5">
        {REASONS.map(({ value, label }) => {
          const checked = chosen.includes(value);
          return (
            <label
              key={value}
              className={cn(
                "cursor-pointer select-none rounded-full px-2.5 py-1 text-xs ring-1 ring-inset transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue",
                checked ? "bg-hue/10 text-fg ring-hue/60" : "bg-surface text-fg-muted ring-line hover:text-fg hover:ring-field",
              )}
            >
              <input
                type="checkbox"
                checked={checked}
                onChange={() => onChange(checked ? chosen.filter((r) => r !== value) : [...chosen, value])}
                className="sr-only"
              />
              {label}
            </label>
          );
        })}
      </div>
      {fixes.length ? (
        <p className="text-xs leading-relaxed text-fg-muted">
          Do you see many like this? Check your{" "}
          {fixes.map((fix, index) => (
            <span key={fix.label}>
              {index === 0 ? "" : index === fixes.length - 1 ? " and " : ", "}
              <Link href={fix.href} className={linkClasses}>
                {fix.label}
              </Link>
            </span>
          ))}
          .
        </p>
      ) : null}
      {chosen.includes("employer") ? <SkipEmployer name={job.company.name} /> : null}
    </fieldset>
  );
}

/** What's left in a list of a job that was just turned down. */
export function TurnedDown({ job, feedback }: { job: JobSummary; feedback: ReturnType<typeof useFeedback> }) {
  const [reasons, setReasons] = useState<Reason[]>([]);
  return (
    <li className="space-y-3 rounded-xl border border-dashed border-field/60 px-4 py-3 text-sm md:px-5">
      <p className="flex items-start justify-between gap-4 text-fg-muted" role="status">
        <span>
          You won&apos;t see <span className="text-fg">{job.title}</span> at {job.company.name} again.
        </span>
        <button
          type="button"
          onClick={() => feedback.mutate(null)}
          disabled={feedback.isPending}
          className={linkClasses}
        >
          Undo
        </button>
      </p>
      <Reasons
        job={job}
        chosen={reasons}
        onChange={(next) => {
          setReasons(next);
          feedback.mutate({ verdict: "bad", reasons: next });
        }}
      />
      <FieldError>{messageOf(feedback.error)}</FieldError>
    </li>
  );
}

function Choice({
  verdict,
  job,
  feedback,
  children,
}: {
  verdict: Verdict;
  job: Job;
  feedback: ReturnType<typeof useFeedback>;
  children: ReactNode;
}) {
  const Icon = ICONS[verdict];
  const chosen = job.feedback === verdict;
  return (
    <Button
      variant="secondary"
      size="sm"
      aria-pressed={chosen}
      disabled={feedback.isPending}
      onClick={() => feedback.mutate(chosen ? null : { verdict, reasons: [] })}
      className={cn("flex-1", chosen && "bg-hue/10 ring-hue/60")}
    >
      <Icon className={cn(chosen && "fill-current")} aria-hidden="true" />
      {children}
    </Button>
  );
}

/** On the page of a job: is it a good match? */
export function FeedbackPanel({ job }: { job: Job }) {
  const feedback = useFeedback(job.id);
  return (
    <Card aria-label="Your verdict" className="space-y-3">
      <div className="flex gap-2">
        <Choice verdict="good" job={job} feedback={feedback}>
          {LABELS.good}
        </Choice>
        <Choice verdict="bad" job={job} feedback={feedback}>
          {LABELS.bad}
        </Choice>
      </div>
      {job.feedback === "bad" ? (
        <Reasons
          job={job}
          chosen={job.feedback_reasons}
          onChange={(reasons) => feedback.mutate({ verdict: "bad", reasons })}
        />
      ) : job.feedback === "good" ? (
        <p className="text-xs leading-relaxed text-fg-muted">
          Kept with your{" "}
          <Link href="/jobs?said=good&places=all" className={linkClasses}>
            good matches
          </Link>
          .
        </p>
      ) : (
        <p className="text-xs leading-relaxed text-fg-muted">
          Jobs that aren&apos;t for you leave your lists. Good ones are kept together.
        </p>
      )}
      <FieldError>{messageOf(feedback.error)}</FieldError>
    </Card>
  );
}
