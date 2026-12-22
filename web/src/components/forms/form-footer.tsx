"use client";

import { Check, CircleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Save and discard buttons with a short status message, at the bottom of a settings card. */
export function FormFooter({
  dirty,
  saving,
  saved,
  error,
  onDiscard,
}: {
  dirty: boolean;
  saving: boolean;
  saved: boolean;
  error: string | null;
  onDiscard: () => void;
}) {
  return (
    <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-line pt-5">
      <Button type="submit" disabled={!dirty || saving}>
        {saving ? "Saving..." : "Save changes"}
      </Button>
      {dirty && !saving ? (
        <Button variant="ghost" onClick={onDiscard}>
          Discard
        </Button>
      ) : null}
      <p className="text-sm" role="status" aria-live="polite">
        {error ? (
          <span className="inline-flex items-center gap-1.5 text-accent-text">
            <CircleAlert className="size-4" aria-hidden="true" />
            {error}
          </span>
        ) : saved && !dirty ? (
          <span className="inline-flex items-center gap-1.5 text-success">
            <Check className="size-4" aria-hidden="true" />
            Saved
          </span>
        ) : null}
      </p>
    </div>
  );
}
