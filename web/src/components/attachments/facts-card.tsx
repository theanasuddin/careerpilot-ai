"use client";

import { Check, Plus } from "lucide-react";
import Link from "next/link";
import { useRef } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Problem } from "@/components/ui/problem";
import { UndoNote } from "@/components/ui/undo-note";
import { useUndoable } from "@/components/ui/use-undoable";
import { countOf } from "@/lib/agent";
import { useSettleFacts } from "@/lib/api/attachments";
import type { AttachmentDetail, PaperFact } from "@/lib/api/client";
import { useUndoOnProfile, type ProfileChange } from "@/lib/api/undo";

type Last =
  | { did: "took"; keys: string[]; change: ProfileChange | null }
  | { did: "left"; keys: string[] };

function Offer({
  fact: { says, now, yes, line },
  busy,
  onYes,
  onNo,
}: {
  fact: PaperFact;
  busy: boolean;
  onYes: () => void;
  onNo: () => void;
}) {
  return (
    <li className="space-y-3 py-4 first:pt-0 last:pb-0 [overflow-wrap:anywhere]">
      <div className="space-y-1">
        <h3 className="text-sm font-medium leading-snug text-fg">{says}</h3>
        {now ? <p className="text-xs leading-relaxed text-fg-muted">{now}</p> : null}
        {line ? (
          <p className="border-l-2 border-line pl-3 text-xs leading-relaxed text-fg-muted">{line}</p>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-1">
        <Button
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={onYes}
          aria-label={`${yes}: ${says}`}
          className="max-w-full"
        >
          <span className="truncate">{yes}</span>
        </Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={onNo} aria-label={`Not for me: ${says}`}>
          Not for me
        </Button>
      </div>
    </li>
  );
}

/** Skills are short, so they stand side by side. */
function Skills({
  facts,
  busy,
  onYes,
  onNo,
}: {
  facts: PaperFact[];
  busy: boolean;
  onYes: (keys: string[]) => void;
  onNo: (keys: string[]) => void;
}) {
  const all = facts.map(({ key }) => key);
  return (
    <li className="space-y-3 py-4 first:pt-0 last:pb-0">
      <div className="space-y-1">
        <h3 className="text-sm font-medium leading-snug text-fg">
          {facts.length === 1 ? "It names a skill" : `It names ${facts.length} skills`} your profile doesn&apos;t have.
        </h3>
        <p className="text-xs leading-relaxed text-fg-muted">Add the ones you could talk about in an interview.</p>
      </div>
      <ul className="flex flex-wrap gap-2">
        {facts.map(({ key, says, yes, line }) => (
          <li key={key}>
            <Button
              size="sm"
              variant="secondary"
              disabled={busy}
              onClick={() => onYes([key])}
              title={line ?? undefined}
              aria-label={yes}
            >
              <Plus aria-hidden="true" />
              {says}
            </Button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-1">
        {facts.length > 1 ? (
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => onYes(all)} className="-ml-3">
            Add all of them
          </Button>
        ) : null}
        <Button
          size="sm"
          variant="ghost"
          disabled={busy}
          onClick={() => onNo(all)}
          className={facts.length > 1 ? undefined : "-ml-3"}
        >
          {facts.length > 1 ? "None of them" : "Not for me"}
        </Button>
      </div>
    </li>
  );
}

/** What a document says that the profile doesn't. Nothing counts before its owner says yes. */
export function FactsCard({ attachment: { id, facts } }: { attachment: AttachmentDetail }) {
  const settle = useSettleFacts(id);
  const undo = useUndoOnProfile();
  const [last, setLast] = useUndoable<Last>();
  const title = useRef<HTMLHeadingElement>(null);

  const skills = facts.filter(({ kind }) => kind === "skill");
  const others = facts.filter(({ kind }) => kind !== "skill");
  const busy = settle.isPending || undo.isPending;

  function take(keys: string[]) {
    undo.reset();
    settle.mutate({ take: keys }, { onSuccess: ({ change }) => setLast({ did: "took", keys, change }) });
    // Its button is about to go, and the keyboard shouldn't have to start over.
    title.current?.focus();
  }

  function leave(keys: string[]) {
    undo.reset();
    settle.mutate({ drop: keys }, { onSuccess: () => setLast({ did: "left", keys }) });
    title.current?.focus();
  }

  function takeBack() {
    if (last?.did === "left") settle.mutate({ bring_back: last.keys });
    else if (last?.change) undo.mutate(last.change);
    setLast(null);
  }

  return (
    <Card aria-labelledby="facts-title">
      <header className="mb-5 space-y-1">
        <div className="flex items-start justify-between gap-4">
          <h2
            ref={title}
            id="facts-title"
            tabIndex={-1}
            className="text-lg font-semibold leading-tight text-fg outline-none"
          >
            For your profile
          </h2>
          {facts.length ? <Chip className="shrink-0">{countOf(facts.length, "thing")}</Chip> : null}
        </div>
        {facts.length ? (
          <p className="text-sm text-fg-muted">
            What it says and your profile doesn&apos;t. Nothing changes until you say yes.
          </p>
        ) : null}
      </header>
      <div className="space-y-4">
        {facts.length ? (
          <ul className="divide-y divide-line">
            {others.map((fact) => (
              <Offer
                key={fact.key}
                fact={fact}
                busy={busy}
                onYes={() => take([fact.key])}
                onNo={() => leave([fact.key])}
              />
            ))}
            {skills.length ? <Skills facts={skills} busy={busy} onYes={take} onNo={leave} /> : null}
          </ul>
        ) : (
          <p className="flex items-start gap-1.5 text-sm text-fg">
            <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
            <span>
              Nothing in it is missing on{" "}
              <Link href="/profile" className="font-medium text-accent-text underline-offset-4 hover:underline">
                your profile
              </Link>
              .
            </span>
          </p>
        )}
        <Problem error={settle.error ?? undo.error} />
      </div>
      {last ? (
        <UndoNote onUndo={takeBack} onClose={() => setLast(null)}>
          {last.did === "left" ? "Left out." : "It's on your profile now."}
        </UndoNote>
      ) : null}
    </Card>
  );
}
