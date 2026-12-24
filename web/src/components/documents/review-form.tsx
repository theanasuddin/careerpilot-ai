"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CircleAlert, LoaderCircle } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Controller, FormProvider, useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { useFirstProblem } from "@/components/forms/use-first-problem";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { AboutFields, firstError } from "@/components/profile/about-fields";
import { AddSections } from "@/components/profile/add-sections";
import { ItemsSection, type ItemsHandle } from "@/components/profile/items-section";
import {
  LanguageRows,
  languageRowsSchema,
  rowProblems,
  toSpokenLanguages,
  type LanguageRow,
} from "@/components/profile/language-rows";
import { SKILLS_HINT } from "@/components/profile/skills-section";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { TagInput } from "@/components/ui/tag-input";
import type { DocumentDetail, Draft, FullProfile, LineRange, ReviewedCv } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { useApplyDocument } from "@/lib/api/queries";
import { toOwnItem, toOwnSection } from "@/lib/own-sections";
import {
  aboutSchema,
  errorForItem,
  LIST_ORDER,
  MAX_LANGUAGES,
  MAX_SKILLS,
  schemaFor,
  toAboutValues,
  toItemValues,
  toProfileInput,
  type AboutValues,
  type EditableItem,
  type ItemKind,
  type ListKind,
} from "@/lib/profile";

type ReviewItem = EditableItem & { kind: ListKind };

type ReviewValues = {
  profile: AboutValues;
  items: ReviewItem[];
  skills: string[];
  languages: LanguageRow[];
};

const reviewSchema = z.object({
  profile: aboutSchema,
  // Entries were checked in their own form. `itemProblems` looks at the untouched ones.
  items: z.array(z.custom<ReviewItem>()),
  skills: z.array(z.string().trim().max(60, "Keep each skill under 60 characters.")).max(MAX_SKILLS),
  languages: languageRowsSchema.max(MAX_LANGUAGES),
});

function toReviewValues(draft: Draft): ReviewValues {
  return {
    profile: toAboutValues(draft),
    items: [
      // All of a new CV is on it, of course.
      ...draft.items.map((item) => ({ ...item, on_cv: true })),
      ...draft.own_sections.map((own) => ({
        ...toOwnItem({ ...own, on_cv: true }),
        kind: "own" as const,
        lines: own.spot,
      })),
    ],
    skills: draft.skills,
    languages: draft.languages.map(({ code, level }) => ({ code, level: level ?? "" })),
  };
}

function itemProblems(items: ReviewItem[]): Record<number, string> {
  const problems: Record<number, string> = {};
  items.forEach((item, index) => {
    const result = schemaFor(item.kind).safeParse(toItemValues(item));
    if (!result.success) problems[index] = `Edit this entry. ${result.error.issues[0].message}`;
  });
  return problems;
}

function toReviewedCv(values: ReviewValues, draft: Draft): ReviewedCv {
  const { phone, ...about } = toProfileInput(values.profile);
  return {
    // A CV without a phone number leaves the one on the profile alone.
    profile: phone || draft.phone ? { ...about, phone } : about,
    items: values.items
      .filter((item): item is EditableItem & { kind: ItemKind } => item.kind !== "own")
      .map(({ kind, title, organization, location, start_date, end_date, is_current, url, highlights, on_cv }) => ({
        kind,
        title,
        organization,
        location,
        start_date,
        end_date,
        is_current,
        url,
        highlights,
        on_cv,
      })),
    own_sections: values.items.filter(({ kind }) => kind === "own").map(toOwnSection),
    skills: values.skills,
    languages: toSpokenLanguages(values.languages),
  };
}

// Corrections survive a visit to another page. They're gone after a reload, which asks first.
const unsaved = new Map<string, ReviewValues>();

export function ReviewForm({
  document,
  draft,
  profile,
  onShowLines,
  onSaved,
}: {
  document: DocumentDetail;
  draft: Draft;
  profile: FullProfile | undefined;
  onShowLines: (lines: LineRange) => void;
  onSaved: () => void;
}) {
  const key = `${document.id}:${document.read_at}`;
  const id = useId();
  const sections = useRef<HTMLDivElement>(null);
  const goToProblem = useFirstProblem(sections);
  const apply = useApplyDocument(document.id);
  const [problems, setProblems] = useState<Record<number, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [editing, setEditing] = useState<ListKind[]>([]);
  // A list that loses its last entry stays, so that it can be put back.
  const [opened, setOpened] = useState<ListKind[]>(() => toReviewValues(draft).items.map(({ kind }) => kind));
  const lists = useRef(new Map<ListKind, ItemsHandle>());
  const [confirming, setConfirming] = useState<ReviewValues | null>(null);

  const original = useMemo(() => toReviewValues(draft), [draft]);
  const form = useForm<ReviewValues>({ resolver: zodResolver(reviewSchema), defaultValues: original });
  const { control, reset, setValue, setError, subscribe, formState } = form;
  const items = useWatch({ control, name: "items" });
  useUnsavedWarning(formState.isDirty);

  useEffect(() => {
    const kept = unsaved.get(key);
    if (kept) reset(kept, { keepDefaultValues: true });
    return subscribe({
      formState: { values: true },
      callback: ({ values }) => void unsaved.set(key, values),
    });
  }, [key, reset, subscribe]);

  /** The entries of one kind, with their places in the whole list. */
  function ofKind(kind: ListKind): { item: ReviewItem; index: number }[] {
    return items.map((item, index) => ({ item, index })).filter(({ item }) => item.kind === kind);
  }

  function replaceKind(kind: ListKind, next: EditableItem[]) {
    const others = items.filter((item) => item.kind !== kind);
    setValue("items", [...others, ...next.map((item) => ({ ...item, kind }))], { shouldDirty: true });
    setProblems({});
    setMessage(null);
  }

  function check(values: ReviewValues) {
    if (editing.length) {
      setMessage("You're still editing an entry. Press Done or Cancel on it first.");
      sections.current?.querySelector(`[data-kind="${editing[0]}"]`)?.scrollIntoView({ block: "start" });
      return;
    }
    const found = itemProblems(values.items);
    setProblems(found);
    if (Object.keys(found).length) {
      setMessage("Some entries need fixing first.");
      goToProblem();
      return;
    }
    setMessage(null);
    if (profile && (profile.items.length || profile.skills.length)) setConfirming(values);
    else save(values);
  }

  function save(values: ReviewValues) {
    apply.mutate(toReviewedCv(values, draft), {
      onSuccess: () => {
        unsaved.delete(key);
        onSaved();
      },
      onError: (error) => {
        setConfirming(null);
        if (!(error instanceof ApiError)) return setMessage("Something went wrong. Try again.");
        const paths = Object.keys(error.fields);
        setMessage(paths.length ? "Some fields need fixing." : error.message);
        for (const path of paths) {
          if (/^(?:items|own_sections)\./.test(path)) continue;
          setError(path as "profile.full_name", { type: "server", message: error.fields[path] });
        }
        const wrong: Record<number, string> = {};
        const sent = { items: 0, own_sections: 0 };
        values.items.forEach(({ kind }, index) => {
          const list = kind === "own" ? "own_sections" : "items";
          const mine = errorForItem(error, sent[list]++, list);
          const [first] = mine instanceof ApiError ? Object.values(mine.fields) : [];
          if (first) wrong[index] = `Edit this entry. ${first}`;
        });
        setProblems(wrong);
        goToProblem();
      },
    });
  }

  async function submit() {
    let refused = false;
    await form.handleSubmit(check, () => {
      refused = true;
      setMessage("Some fields need fixing.");
    })();
    if (refused) goToProblem();
  }

  function add(kind: ListKind, heading?: string) {
    flushSync(() => setOpened((kinds) => [...kinds, kind]));
    lists.current.get(kind)?.add(heading);
  }

  const shown = LIST_ORDER.filter((kind) => opened.includes(kind) || items.some((item) => item.kind === kind));
  const keepsSome = [...(profile?.items ?? []), ...(profile?.own_sections ?? [])].some(({ on_cv }) => !on_cv);
  const languageErrors = formState.errors.languages;

  return (
    <FormProvider {...form}>
      <div ref={sections} className="space-y-6">
        <Card aria-labelledby={`${id}-about`}>
          <CardHeader id={`${id}-about`} title="About you" />
          <AboutFields prefix="profile." unsure={draft.unsure} />
        </Card>

        {shown.map((kind) => {
          const entries = ofKind(kind);
          return (
            <ItemsSection
              key={kind}
              ref={(list) => {
                if (list) lists.current.set(kind, list);
                else lists.current.delete(kind);
              }}
              kind={kind}
              items={entries.map(({ item }) => item)}
              problems={Object.fromEntries(
                entries.flatMap(({ index }, place) => (problems[index] ? [[place, problems[index]]] : [])),
              )}
              submitLabel="Done"
              onSave={(next) => replaceKind(kind, next)}
              onEditingChange={(open) =>
                setEditing((kinds) => (open ? [...new Set([...kinds, kind])] : kinds.filter((other) => other !== kind)))
              }
              source={{ text: document.lines, show: onShowLines }}
            />
          );
        })}
        <AddSections shown={shown} own={ofKind("own").map(({ item }) => item.title)} onAdd={add} />

        <Card aria-labelledby={`${id}-skills`}>
          <CardHeader
            id={`${id}-skills`}
            title="Skills"
            description="Every job is compared with this list, so remove what you don't want to work with."
          />
          <Controller
            control={control}
            name="skills"
            render={({ field, fieldState }) => {
              const fieldId = `${id}-skills-field`;
              const error = firstError(fieldState.error);
              return (
                <Field id={fieldId} label="Your skills" hint={SKILLS_HINT} error={error}>
                  <TagInput
                    id={fieldId}
                    value={field.value}
                    onChange={field.onChange}
                    max={MAX_SKILLS}
                    maxLength={60}
                    itemLabel="skill"
                    invalid={Boolean(error)}
                    describedBy={error ? `${fieldId}-error` : `${fieldId}-hint`}
                  />
                </Field>
              );
            }}
          />
        </Card>

        <Card aria-labelledby={`${id}-languages`}>
          <CardHeader
            id={`${id}-languages`}
            title="Languages"
            description="Many jobs in Finland ask for Finnish. Your level shows which of them are open to you."
          />
          <Controller
            control={control}
            name="languages"
            render={({ field }) => (
              <LanguageRows
                rows={field.value}
                onChange={field.onChange}
                problems={languageErrors ? rowProblems(field.value) : {}}
                unsure={draft.languages.filter(({ level }) => !level).map(({ code }) => code)}
              />
            )}
          />
        </Card>

        <div className="sticky bottom-0 z-20 -mx-5 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line bg-fill/90 px-5 py-4 backdrop-blur lg:mx-0 lg:rounded-t-xl lg:border-x">
          <Button onClick={() => void submit()} disabled={apply.isPending}>
            {apply.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            Save as my profile
          </Button>
          <p className="min-w-0 flex-1 text-sm text-fg-muted" role="status" aria-live="polite">
            {message ? (
              <span className="inline-flex items-start gap-1.5 text-accent-text">
                <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                {message}
              </span>
            ) : (
              "Nothing is saved until you press this."
            )}
          </p>
        </div>
      </div>
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(open) => {
          if (!open) setConfirming(null);
        }}
        title="Replace your profile?"
        description={`What you see here takes the place of everything on your profile now, including changes you made there by hand.${
          keepsSome ? " Only what you keep off your CV stays." : ""
        }`}
        confirm="Replace it"
        pending={apply.isPending}
        onConfirm={() => confirming && save(confirming)}
      />
    </FormProvider>
  );
}
