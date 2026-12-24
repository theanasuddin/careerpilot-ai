"use client";

import { LoaderCircle, Pencil } from "lucide-react";
import { useImperativeHandle, useRef, useState, type Ref } from "react";
import { flushSync } from "react-dom";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import type { FullProfile } from "@/lib/api/client";
import { useSaveLanguages } from "@/lib/api/queries";
import { goTo } from "@/lib/go-to";
import { languageName, levelLabel } from "@/lib/languages";

import { LanguageRows, rowProblems, toSpokenLanguages, type LanguageRow } from "./language-rows";

/** For what's elsewhere on the page and leads here, to a language that's missing. */
export type LanguagesHandle = { add: (code: string) => void };

export function LanguagesSection({
  languages,
  ref,
}: {
  languages: FullProfile["languages"];
  ref?: Ref<LanguagesHandle>;
}) {
  const card = useRef<HTMLElement>(null);
  const [draft, setDraft] = useState<LanguageRow[] | null>(null);
  const [problems, setProblems] = useState<Record<number, string>>({});
  const save = useSaveLanguages();
  useUnsavedWarning(draft !== null);

  useImperativeHandle(ref, () => ({
    add(code) {
      const rows: LanguageRow[] = draft ?? languages;
      flushSync(() => setDraft(rows.some((row) => row.code === code) ? rows : [...rows, { code, level: "" }]));
      // Whatever nobody has picked yet comes next.
      goTo([...(card.current?.querySelectorAll("select") ?? [])].find((select) => !select.value));
    },
  }));

  function close() {
    setDraft(null);
    setProblems({});
    save.reset();
  }

  async function submit(rows: LanguageRow[]) {
    const found = rowProblems(rows);
    setProblems(found);
    if (Object.keys(found).length) return;
    try {
      await save.mutateAsync(toSpokenLanguages(rows));
      close();
    } catch {
      // The message comes from save.error.
    }
  }

  return (
    <Card ref={card} id="languages" aria-labelledby="languages-title" className="scroll-mt-24">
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
          <Problem error={save.error} />
          <div className="flex gap-2">
            <Button size="sm" disabled={save.isPending} onClick={() => void submit(draft)}>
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
