"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Send } from "lucide-react";
import { useMemo, useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { FormFooter } from "@/components/forms/form-footer";
import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { useStoredValues } from "@/components/forms/use-stored-values";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { Field, Select } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useClientValue } from "@/components/ui/use-client-value";
import { momentPhrase } from "@/lib/applications";
import type { EmailSettings } from "@/lib/api/client";
import { useEmailSettings, useSaveEmailSettings, useTryEmail } from "@/lib/api/emails";
import { countOf } from "@/lib/agent";

const HOURS = Array.from({ length: 24 }, (_, hour) => hour);
const SCORES = ["75", "80", "85", "90"];

const emailsSchema = z.object({
  daily: z.boolean(),
  hour: z.number().int().min(0).max(23),
  timezone: z.string(),
  alerts: z.boolean(),
  alerts_from: z.number().int().min(60).max(100),
  closing: z.boolean(),
  interviews: z.boolean(),
  weekly: z.boolean(),
});

type EmailsValues = z.infer<typeof emailsSchema>;

const FIELDS = ["daily", "hour", "timezone", "alerts", "alerts_from", "closing", "interviews", "weekly"] as const;

function toValues(settings: EmailSettings): EmailsValues {
  const { daily, hour, timezone, alerts, alerts_from, closing, interviews, weekly } = settings;
  return { daily, hour, timezone, alerts, alerts_from, closing, interviews, weekly };
}

export function EmailsSection({ inDemo = false }: { inDemo?: boolean }) {
  return (
    <Card id="emails" aria-labelledby="emails-title" className="scroll-mt-24">
      <CardHeader
        id="emails-title"
        title="Emails"
        description="Landswell looks for jobs every day, also when you don't open it. This is how you hear about them."
      />
      {inDemo ? (
        <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
          The demo has nobody to write to. With an account, you get an email at the hour you choose, with
          up to five jobs and a reason for each, on days when there&apos;s something to say. When a new job
          fits you very well, another one comes right away. You also hear from us the evening before a job
          on your board closes or an interview, and on Fridays about your week.
        </p>
      ) : (
        <Emails />
      )}
    </Card>
  );
}

function Emails() {
  const { data: settings, error, refetch } = useEmailSettings();
  if (settings) return <EmailsForm settings={settings} />;
  if (!error) return <Skeleton className="h-56 rounded-lg" />;
  return (
    <div className="space-y-3">
      <Problem error={error} />
      <Button variant="secondary" size="sm" onClick={() => void refetch()}>
        Try again
      </Button>
    </div>
  );
}

function EmailsForm({ settings }: { settings: EmailSettings }) {
  const save = useSaveEmailSettings();
  const [saved, flashSaved] = useSavedFlash();
  const [formError, setFormError] = useState<string | null>(null);

  const stored = useMemo(() => toValues(settings), [settings]);
  const {
    control,
    register,
    handleSubmit,
    reset,
    setError,
    setValue,
    formState: { errors, isDirty },
  } = useForm<EmailsValues>({ resolver: zodResolver(emailsSchema), defaultValues: stored });
  useStoredValues(reset, stored);
  useUnsavedWarning(isDirty);
  const [daily, timezone, alerts] = useWatch({ control, name: ["daily", "timezone", "alerts"] });
  const here = useClientValue(() => Intl.DateTimeFormat().resolvedOptions().timeZone, timezone);

  async function onSubmit(values: EmailsValues) {
    setFormError(null);
    try {
      reset(toValues(await save.mutateAsync(values)));
      flashSaved();
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
    }
  }

  return (
    <>
      {settings.available ? null : (
        <p className="mb-5">
          <CheckNote>
            Landswell can&apos;t send emails yet. What you choose here counts from the day it can.
          </CheckNote>
        </p>
      )}
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-6">
        <div className="space-y-4">
          <Switch
            label="Daily email"
            hint="Up to five jobs with a reason for each, and what's coming up on your board. You only get one on days when there's something to say."
            {...register("daily")}
          />
          {daily ? (
            <Field
              id="email-hour"
              label="When"
              error={errors.hour?.message ?? errors.timezone?.message}
              hint={
                <>
                  By the clock in {placeOf(timezone)}.{" "}
                  {here === timezone ? null : (
                    <button
                      type="button"
                      onClick={() => setValue("timezone", here, { shouldDirty: true })}
                      className="font-medium text-accent-text underline-offset-4 hover:underline"
                    >
                      Use the one in {placeOf(here)}
                    </button>
                  )}
                </>
              }
            >
              <Select
                id="email-hour"
                aria-describedby="email-hour-hint"
                className="max-w-40"
                {...register("hour", { valueAsNumber: true })}
              >
                {HOURS.map((hour) => (
                  <option key={hour} value={hour}>
                    {hour}:00
                  </option>
                ))}
              </Select>
            </Field>
          ) : null}
        </div>

        <div className="space-y-4 border-t border-line pt-6">
          <Switch
            label="An email right away for a very good match"
            hint="For a new job that scores high, so you can be among the first to apply. At most one every four hours, between 8:00 and 21:00."
            {...register("alerts")}
          />
          {alerts ? (
            <Controller
              control={control}
              name="alerts_from"
              render={({ field }) => (
                <SingleChoiceChips
                  name="alerts_from"
                  legend="From a score of"
                  options={SCORES.map((score) => ({ value: score, label: score }))}
                  value={String(field.value)}
                  onChange={(score) => field.onChange(Number(score))}
                />
              )}
            />
          ) : null}
        </div>

        <div className="space-y-6 border-t border-line pt-6">
          <Switch
            label="A note the evening before a saved job closes"
            hint="It says whether your letter and your CV for the job are ready. You get none for a job you saved that same afternoon."
            {...register("closing")}
          />
          <Switch
            label="The evening before an interview"
            hint="When and where it is, who you'll meet, what to get across and what to ask them."
            {...register("interviews")}
          />
          <Switch
            label="Your week, on Fridays"
            hint="At 16:00: what you sent, who answered, which of our picks are still open and what the next week has."
            {...register("weekly")}
          />
        </div>

        <FormFooter
          dirty={isDirty}
          saving={save.isPending}
          saved={saved}
          error={formError}
          onDiscard={() => {
            reset();
            setFormError(null);
          }}
        />
      </form>
      {settings.available ? <TryIt settings={settings} /> : null}
    </>
  );
}

/** "Helsinki" for Europe/Helsinki, and UTC as it is. */
function placeOf(timezone: string): string {
  return (timezone.split("/").at(-1) ?? timezone).replaceAll("_", " ");
}

function TryIt({ settings }: { settings: EmailSettings }) {
  const send = useTryEmail();
  const { last, tries_left: left } = settings;

  return (
    <div className="mt-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-line pt-5">
      <div className="min-w-0 space-y-1 text-xs leading-relaxed text-fg-muted">
        {last?.sent_at ? <p>The last one went out {momentPhrase(last.sent_at)}.</p> : null}
        {last?.error && !send.isError ? (
          <p>
            <CheckNote>
              The last one, {momentPhrase(last.created_at)}, didn&apos;t go out. {last.error}
            </CheckNote>
          </p>
        ) : null}
        {send.isSuccess ? (
          <p role="status">
            <span className="text-success">Sent to {settings.address}.</span> If you don&apos;t see it in a
            minute, look in your spam folder and mark it as not spam. Gmail may have put it under Promotions.
            Drag it to Primary a few times, and Gmail learns where these belong.
          </p>
        ) : null}
        <Problem error={send.error} />
        <p>
          {left
            ? `You can have one sent right away, ${countOf(left, "more time")} today.`
            : "You've had today's test emails. There are more tomorrow."}
        </p>
      </div>
      <Button variant="secondary" size="sm" disabled={send.isPending || !left} onClick={() => send.mutate()}>
        <Send aria-hidden="true" />
        {send.isPending ? "Sending..." : "Send me one now"}
      </Button>
    </div>
  );
}
