"use client";

import { ArrowLeft, Check } from "lucide-react";
import Link from "next/link";

import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import type { WritingChoices } from "@/lib/api/client";
import { useSaveWriting, useWriting } from "@/lib/api/writing";

import { InEveryTone } from "./in-every-tone";
import { OwnWay } from "./own-way";
import { TonePicker } from "./tone-picker";

/** What letters and answers sound like. Every choice counts at once. */
export function WritingView() {
  const { data: page, error, refetch } = useWriting();
  const save = useSaveWriting();
  const [saved, flashSaved] = useSavedFlash();
  useScrollToHash(page !== undefined);
  useOnLeave(() => save.reset());

  function choose(choices: WritingChoices) {
    save.mutate(choices, { onSuccess: flashSaved });
  }

  // What they've just picked shows at once, and what comes of it a moment later.
  const choices = save.isPending ? save.variables : page?.choices;
  return (
    <div className="space-y-6">
      <Link
        href="/documents"
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to your documents
      </Link>
      <PageHeader
        title="How you write"
        description="A model writes your letters and answers. Here you say what they sound like, and it can be you."
        action={
          <p role="status" className="flex min-h-5 items-center gap-1.5 text-sm text-fg-muted">
            {saved && !save.isPending ? (
              <>
                <Check className="size-4 text-success" aria-hidden="true" />
                Saved
              </>
            ) : null}
          </p>
        }
      />
      <Problem error={save.error} />
      {page && choices ? (
        <div className="space-y-6">
          <TonePicker page={page} choices={choices} onChoose={choose} />
          <OwnWay page={page} choices={choices} onChoose={choose} />
          <InEveryTone choices={choices} onChoose={choose} />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div className="space-y-6">
          <Skeleton className="h-96 rounded-xl" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      )}
    </div>
  );
}
