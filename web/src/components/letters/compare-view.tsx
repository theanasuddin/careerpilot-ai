"use client";

import { ArrowLeft, Check, Columns2, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { Unbroken } from "@/components/ui/unbroken";
import { countOf } from "@/lib/agent";
import type { WrittenText } from "@/lib/api/client";
import { usePreviousText, useText, useTexts } from "@/lib/api/texts";
import { cn } from "@/lib/cn";
import { countWords, isOpen } from "@/lib/letters";
import { describeVersions, paragraphLines, paragraphsOf, toldTwice } from "@/lib/writing";

const letterHref = (applicationId: string) => `/applications/${applicationId}#letter`;

/** Which of the two a paragraph comes from: the letter that's there, or the version before it. */
type Side = 0 | 1;
const SIDES: Side[] = [0, 1];
const NAMES = ["Draft A", "Draft B"] as const;

/** One paragraph of one version, as something to pick. */
function Paragraph({
  group,
  version,
  text,
  toSettle,
  language,
  checked,
  onPick,
}: {
  /** The name of the radio buttons it belongs to. */
  group: string;
  /** What this version is called. */
  version: string;
  /** Left out when this version has fewer paragraphs. */
  text?: string;
  /** Sentences in it that need a look. */
  toSettle: number;
  language: string | null;
  checked: boolean;
  onPick: () => void;
}) {
  const id = useId();
  return (
    <label
      className={cn(
        "flex cursor-pointer gap-3 rounded-lg p-4 ring-1 transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue sm:p-5",
        checked ? "bg-hue/5 ring-hue/60" : "bg-input ring-line hover:ring-field",
      )}
    >
      <input
        type="radio"
        name={group}
        checked={checked}
        aria-label={text ? version : `Leave it out, like ${version}`}
        aria-describedby={text ? id : undefined}
        onChange={onPick}
        className="sr-only"
      />
      <span
        aria-hidden="true"
        className={cn(
          "mt-1 grid size-4 shrink-0 place-items-center rounded-full ring-1 ring-inset",
          checked ? "bg-accent-fill ring-accent-fill" : "ring-field",
        )}
      >
        {checked ? <span className="size-1.5 rounded-full bg-white" /> : null}
      </span>
      <span className="min-w-0 space-y-2">
        <span className="block text-xs font-medium text-fg-muted lg:hidden">{version}</span>
        {text ? (
          <>
            <span
              id={id}
              lang={language ?? undefined}
              className="block whitespace-pre-line text-[0.9375rem] leading-[1.7] text-fg [overflow-wrap:anywhere]"
            >
              <Unbroken text={text} />
            </span>
            {toSettle ? (
              <span className="block text-xs text-fg-muted">
                {toSettle === 1 ? "One sentence" : `${toSettle} sentences`} in it still {toSettle === 1 ? "needs" : "need"} a
                look.
              </span>
            ) : null}
          </>
        ) : (
          <span className="block text-sm leading-relaxed text-fg-muted">
            This draft ends earlier. Leave the paragraph out.
          </span>
        )}
      </span>
    </label>
  );
}

function Comparison({ applicationId, letter, before }: { applicationId: string; letter: WrittenText; before: WrittenText }) {
  const id = useId();
  const router = useRouter();
  const { mix } = useText(applicationId, letter.id);
  const versions = [letter, before];
  const special = describeVersions(letter);
  const texts = versions.map(paragraphsOf);
  const lines = versions.map(paragraphLines);
  const rows = Math.max(...texts.map(({ length }) => length));
  // It begins with the one that's there. A paragraph they haven't touched stays with it.
  const [picked, setPicked] = useState<Side[]>([]);
  const side = (row: number): Side => picked[row] ?? 0;
  const all = Array.from({ length: rows }, (_, row) => row);
  const kept = all.filter((row) => texts[side(row)]![row]);
  const chosen = kept.map((row) => texts[side(row)]![row]!);
  const twice = toldTwice(lines, all.map(side));
  const from = new Set(kept.map(side));
  const words = countWords(chosen.join("\n\n"));

  const pick = (row: number, next: Side) => setPicked(all.map((each) => (each === row ? next : side(each))));

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
          {SIDES.map((each) => (
            <div key={each} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-lg bg-surface px-4 py-3 ring-1 ring-line sm:px-5">
              <div className="min-w-0 flex-1 basis-40">
                <h2 className="font-semibold leading-snug text-fg">{NAMES[each]}</h2>
                <p className="text-sm text-fg-muted">
                  {[special[each], countOf(versions[each]!.words, "word")].filter(Boolean).join(", ")}
                </p>
              </div>
              <Button size="sm" variant="secondary" onClick={() => setPicked(all.map(() => each))}>
                Take all of it <span className="sr-only">({NAMES[each]})</span>
              </Button>
            </div>
          ))}
        </div>
        {all.map((row) => (
          <fieldset key={row} className="grid grid-cols-1 gap-x-6 gap-y-3 lg:grid-cols-2">
            <legend className="mb-2 text-xs font-medium text-fg-muted lg:sr-only">Paragraph {row + 1}</legend>
            {SIDES.map((each) => (
              <Paragraph
                key={each}
                group={`${id}-${row}`}
                version={NAMES[each]}
                text={texts[each]![row]}
                toSettle={(lines[each]![row] ?? []).flatMap(({ sentences }) => sentences).filter(isOpen).length}
                language={versions[each]!.language}
                checked={side(row) === each}
                onPick={() => pick(row, each)}
              />
            ))}
          </fieldset>
        ))}
      </div>

      <div className="space-y-3">
        {twice ? (
          <p role="status" className="text-sm text-fg">
            Paragraphs {twice[0] + 1} and {twice[1] + 1} rest on the same lines of your profile, so together they may say
            the same thing twice.
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <Button disabled={mix.isPending || !chosen.length} onClick={() => mix.mutate(chosen, { onSuccess: () => router.push(letterHref(applicationId)) })}>
            {mix.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Check aria-hidden="true" />}
            Use this letter
          </Button>
          <p role="status" className="text-sm text-fg-muted">
            {countOf(words, "word")},{" "}
            {from.size > 1 ? "with paragraphs from both" : `all from ${NAMES[side(kept[0] ?? 0)]}`}.{" "}
            {letter.approved_at && !(from.size === 1 && from.has(0)) ? "It needs your approval again. " : null}
            You can go on editing it.
          </p>
        </div>
        <Problem error={mix.error} />
      </div>
    </div>
  );
}

/** The version before is asked for once there is one. */
function WithBefore({ applicationId, letter }: { applicationId: string; letter: WrittenText }) {
  const { data: before, error, refetch } = usePreviousText(letter.id);
  if (before) {
    // What's picked belongs to these two.
    return <Comparison key={letter.updated_at} applicationId={applicationId} letter={letter} before={before} />;
  }
  if (error) return <LoadError error={error} onRetry={() => void refetch()} />;
  return <Skeleton className="h-96 rounded-xl" />;
}

/** Two drafts side by side, to take one of them or some of each. */
export function CompareView({ applicationId }: { applicationId: string }) {
  const { data: texts, error, refetch } = useTexts(applicationId);
  const letter = texts?.letter;
  return (
    <div data-wide className="space-y-6">
      <Link
        href={letterHref(applicationId)}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to the application
      </Link>
      <PageHeader title="Two drafts" description="Take the one that reads better to you, or a paragraph from each." />
      {letter?.before && letter.status !== "writing" ? (
        <WithBefore applicationId={applicationId} letter={letter} />
      ) : texts ? (
        <EmptyState
          icon={Columns2}
          title={letter?.status === "writing" ? "One of them is still being written" : "There's just one version of this letter"}
          action={
            <ButtonLink href={letterHref(applicationId)} variant="secondary">
              Go to the letter
            </ButtonLink>
          }
        >
          {letter?.status === "writing"
            ? "Look at the letter to see how far it is."
            : "Ask for a new draft, and the two will stand here next to each other."}
        </EmptyState>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <Skeleton className="h-96 rounded-xl" />
      )}
    </div>
  );
}
