"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Card, CardHeader } from "@/components/ui/card";
import { describedBy, Field, Input, Textarea } from "@/components/ui/field";
import type { Profile } from "@/lib/api/client";
import { useSaveProfile } from "@/lib/api/queries";

import { applyServerErrors } from "./apply-server-errors";
import { FormFooter } from "./form-footer";
import { useSavedFlash } from "./use-saved-flash";
import { useUnsavedWarning } from "./use-unsaved-warning";

const tooLong = (max: number) => `Keep it under ${max} characters.`;

const profileSchema = z.object({
  full_name: z.string().trim().max(120, tooLong(120)),
  headline: z.string().trim().max(160, tooLong(160)),
  city: z.string().trim().max(80, tooLong(80)),
  country: z.string().trim().max(80, tooLong(80)),
  summary: z.string().trim().max(2000, tooLong(2000)),
});

type ProfileValues = z.infer<typeof profileSchema>;

const FIELDS = ["full_name", "headline", "city", "country", "summary"] as const;

function toValues(profile: Profile): ProfileValues {
  return {
    full_name: profile.full_name ?? "",
    headline: profile.headline ?? "",
    city: profile.city ?? "",
    country: profile.country ?? "",
    summary: profile.summary ?? "",
  };
}

export function ProfileForm({ profile }: { profile: Profile }) {
  const save = useSaveProfile();
  const [saved, flashSaved] = useSavedFlash();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    setError,
    control,
    formState: { errors, isDirty },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: toValues(profile),
  });
  useUnsavedWarning(isDirty);

  const summaryLength = useWatch({ control, name: "summary" })?.length ?? 0;

  async function onSubmit(values: ProfileValues) {
    setFormError(null);
    try {
      const saved = await save.mutateAsync({
        full_name: values.full_name || null,
        headline: values.headline || null,
        city: values.city || null,
        country: values.country || null,
        summary: values.summary || null,
      });
      reset(toValues(saved));
      flashSaved();
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
    }
  }

  return (
    <Card id="profile" aria-labelledby="profile-title" className="scroll-mt-24">
      <CardHeader
        id="profile-title"
        title="Profile"
        description="How CareerPilot describes you in cover letters and to the agent."
      />
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <div className="grid gap-5 md:grid-cols-2">
          <Field id="full_name" label="Full name" error={errors.full_name?.message}>
            <Input
              id="full_name"
              autoComplete="name"
              {...register("full_name")}
              {...describedBy("full_name", { error: errors.full_name })}
            />
          </Field>
          <Field
            id="headline"
            label="Headline"
            hint="One line, like the one under your name on LinkedIn."
            error={errors.headline?.message}
          >
            <Input
              id="headline"
              placeholder="Data engineer, Python and Spark"
              {...register("headline")}
              {...describedBy("headline", { hint: true, error: errors.headline })}
            />
          </Field>
          <Field id="city" label="City" optional error={errors.city?.message}>
            <Input
              id="city"
              autoComplete="address-level2"
              {...register("city")}
              {...describedBy("city", { error: errors.city })}
            />
          </Field>
          <Field id="country" label="Country" optional error={errors.country?.message}>
            <Input
              id="country"
              autoComplete="country-name"
              {...register("country")}
              {...describedBy("country", { error: errors.country })}
            />
          </Field>
          <Field
            id="summary"
            label="About you"
            optional
            className="md:col-span-2"
            hint={`A few sentences in your own words. The agent uses them to match your tone. ${summaryLength} of 2,000 characters.`}
            error={errors.summary?.message}
          >
            <Textarea
              id="summary"
              rows={5}
              {...register("summary")}
              {...describedBy("summary", { hint: true, error: errors.summary })}
            />
          </Field>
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
    </Card>
  );
}
