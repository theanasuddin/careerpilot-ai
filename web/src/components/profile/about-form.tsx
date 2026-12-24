"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { FormProvider, useForm } from "react-hook-form";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { FormFooter } from "@/components/forms/form-footer";
import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { useStoredValues } from "@/components/forms/use-stored-values";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Card, CardHeader } from "@/components/ui/card";
import type { Profile } from "@/lib/api/client";
import { useSaveProfile } from "@/lib/api/queries";
import { aboutSchema, toAboutValues, toProfileInput, type AboutValues } from "@/lib/profile";

import { AboutFields } from "./about-fields";

const FIELDS = ["full_name", "phone", "headline", "city", "country", "summary", "links"] as const;

export function AboutForm({ profile }: { profile: Omit<Profile, "email" | "updated_at"> }) {
  const save = useSaveProfile();
  const [saved, flashSaved] = useSavedFlash();
  const [formError, setFormError] = useState<string | null>(null);
  const stored = useMemo(() => toAboutValues(profile), [profile]);
  const form = useForm<AboutValues>({ resolver: zodResolver(aboutSchema), defaultValues: stored });
  const { isDirty } = form.formState;
  useStoredValues(form.reset, stored);
  useUnsavedWarning(isDirty);

  async function onSubmit(values: AboutValues) {
    setFormError(null);
    try {
      form.reset(toAboutValues(await save.mutateAsync(toProfileInput(values))));
      flashSaved();
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, form.setError));
    }
  }

  return (
    <Card id="about" aria-labelledby="about-title" className="scroll-mt-24">
      <CardHeader
        id="about-title"
        title="About you"
        description="How CareerPilot introduces you in cover letters and to the agent."
      />
      <FormProvider {...form}>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
          <AboutFields id="about" />
          <FormFooter
            dirty={isDirty}
            saving={save.isPending}
            saved={saved}
            error={formError}
            onDiscard={() => {
              form.reset();
              setFormError(null);
            }}
          />
        </form>
      </FormProvider>
    </Card>
  );
}
