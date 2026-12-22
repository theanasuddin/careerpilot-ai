"use client";

import { LoaderCircle, Pencil } from "lucide-react";
import { useState } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { FieldError } from "@/components/ui/field";
import type { FullProfile } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { useSaveLanguages } from "@/lib/api/queries";
import { languageName, levelLabel } from "@/lib/languages";

import { LanguageRows, rowProblems, toSpokenLanguages, type LanguageRow } from "./language-rows";

export function LanguagesSection({ languages }: { languages: FullProfile["languages"] }) {
  const [draft, setDraft] = useState<LanguageRow[] | null>(null);
  const [problems, setProblems] = useState<Record<number, string>>({});
  const save = useSaveLanguages();
  useUnsavedWarning(draft !== null);

  function close() {
    setDraft(null);
    setProblems({});
    save.reset();
  }

  function submit(rows: LanguageRow[]) {
    const found = rowProblems(rows);
    setProblems(found);
    if (Object.keys(found).length === 0) save.mutate(toSpokenLanguages(rows), { onSuccess: close });
  }

  return (
    <Card id="languages" aria-labelledby="languages-title" className="scroll-mt-24">
      <CardHeader
        id="languages-title"
        title="Languages"
        alone={!languages.length && !draft}
        description={
          languages.length || draft
            ? undefined
            : "Many jobs in Finland ask for Finnish. Your level shows which of them are open to you."
        }
        action={
          draft ? null : (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setDraft(languages.length ? languages : [{ code: "", level: "" }])}
            >
              <Pencil aria-hidden="true" />
              {languages.length ? "Edit" : "Add languages"}
            </Button>
          )
        }
      />
      {draft ? (
        <div className="space-y-5">
          <LanguageRows rows={draft} onChange={setDraft} problems={problems} />
          <FieldError>
            {save.error ? (save.error instanceof ApiError ? save.error.message : "Something went wrong. Try again.") : null}
          </FieldError>
          <div className="flex gap-2">
            <Button size="sm" disabled={save.isPending} onClick={() => submit(draft)}>
              {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
              Save
            </Button>
            <Button variant="ghost" size="sm" disabled={save.isPending} onClick={close}>
              Cancel
            </Button>
          </div>
        </div>
      ) : languages.length ? (
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          {languages.map((language) => (
            <div key={language.code} className="flex items-baseline justify-between gap-4 border-b border-line pb-2">
              <dt className="font-medium text-fg">{languageName(language.code)}</dt>
              <dd className="text-fg-muted">{levelLabel(language.level)}</dd>
            </div>
          ))}
        </dl>
      ) : null}
    </Card>
  );
}
