"use client";

import { LoaderCircle } from "lucide-react";
import { useState, type FormEvent, type KeyboardEvent } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import type { CvWording } from "@/lib/api/client";

import { usePlace } from "./place";

const LABELS: Record<CvWording["kind"], string> = {
  headline: "Headline",
  summary: "Summary",
  line: "This line",
};
const LONGEST: Record<CvWording["kind"], number> = { headline: 160, summary: 2000, line: 1000 };

/** A headline, a summary or a line in someone's own words. */
export function WordingEditor({
  kind,
  text,
  pending,
  error,
  onSave,
  onCancel,
}: {
  kind: CvWording["kind"];
  text: string;
  pending: boolean;
  error: unknown;
  onSave: (text: string) => void;
  onCancel: () => void;
}) {
  const { written } = usePlace();
  const [draft, setDraft] = useState(text);
  useUnsavedWarning(draft !== text);

  function save() {
    if (!pending) onSave(draft.trim());
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      onCancel();
    }
    // Only a summary has more than one paragraph.
    if (event.key === "Enter" && (kind !== "summary" || event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      save();
    }
  }

  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        save();
      }}
      className="my-2 space-y-2"
    >
      <Textarea
        aria-label={LABELS[kind]}
        lang={written}
        autoFocus
        rows={kind === "summary" ? 4 : 1}
        value={draft}
        maxLength={LONGEST[kind]}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={onKeyDown}
        className="min-h-0! field-sizing-content text-[0.9375rem]!"
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" variant="secondary" disabled={pending}>
          {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        {text ? (
          <p className="text-xs text-fg-muted">
            Leave it empty to do without {kind === "line" ? "this line" : `a ${kind}`}.
          </p>
        ) : null}
      </div>
      <Problem error={error} />
    </form>
  );
}
