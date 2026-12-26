"use client";

import { ArrowRight, Download, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { Chip } from "@/components/ui/chip";
import { Fold } from "@/components/ui/fold";
import { LoadError } from "@/components/ui/load-error";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import { countOf } from "@/lib/agent";
import { useChoosePack, useDownloadPack, usePack, usePutInPack } from "@/lib/api/attachments";
import type { ApplicationDetail, Attachment, Pack, PackPart, Wanted } from "@/lib/api/client";
import { joined, SHOWS, sizeLabel } from "@/lib/attachments";
import { cn } from "@/lib/cn";
import { goToCard } from "@/lib/go-to";
import {
  askedFor,
  isDocument,
  inTwo,
  isPicked,
  linesOf,
  nameOf,
  pickedIn,
  samePicks,
  suggestedIn,
  toggled,
} from "@/lib/packs";

import { AddButton, AddingSays } from "./adding";
import { useAdding, type Adding } from "./use-adding";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";
/** More than this many that stay at home are folded away. */
const FEW = 2;

const pageOf = (id: string, applicationId: string) => `/documents/attachments/${id}?for=${applicationId}`;

function PartRow({
  part: { key, label, name, why, ready, pages, size_bytes, shows },
  applicationId,
  picked,
  downloading,
  onPick,
  onDownload,
}: {
  part: PackPart;
  applicationId: string;
  picked: boolean;
  downloading: boolean;
  onPick: (picked: boolean) => void;
  onDownload: () => void;
}) {
  const id = useId();
  // What isn't there yet can't go along, whatever they've picked.
  const goes = ready && picked;
  return (
    <li className="flex items-start gap-3 py-4 first:pt-0 last:pb-0">
      <input
        id={id}
        type="checkbox"
        checked={goes}
        disabled={!ready}
        aria-describedby={`${id}-why`}
        onChange={({ target }) => onPick(target.checked)}
        className="mt-0.5 size-4 shrink-0 accent-accent-fill"
      />
      <div className="min-w-0 flex-1 space-y-1 [overflow-wrap:anywhere]">
        <label
          htmlFor={id}
          className={cn(
            "block text-sm font-medium leading-snug",
            goes ? "text-fg" : "text-fg-muted",
            ready && "cursor-pointer",
          )}
        >
          {label}
        </label>
        <p id={`${id}-why`} className="text-xs leading-relaxed text-fg-muted">
          {why}
        </p>
        {goes ? (
          <button
            type="button"
            disabled={downloading}
            onClick={onDownload}
            className={cn(linkClasses, "relative flex items-start gap-1.5 text-left text-xs leading-relaxed")}
          >
            {downloading ? (
              <LoaderCircle className="mt-0.5 size-3.5 shrink-0 animate-spin" aria-hidden="true" />
            ) : (
              <Download className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
            )}
            <span>
              <span className="sr-only">Download</span> {name}
              {pages && size_bytes ? (
                <span className="font-normal text-fg-muted">, {sizeLabel({ pages, size_bytes })}</span>
              ) : null}
            </span>
          </button>
        ) : null}
        {goes && shows.length ? (
          <CheckNote>
            It shows {joined(shows.map((each) => SHOWS[each]))}.{" "}
            <Link href={pageOf(key, applicationId)} className={linkClasses}>
              Cover it
            </Link>
          </CheckNote>
        ) : null}
      </div>
      {isDocument({ key }) ? (
        <ButtonLink
          href={pageOf(key, applicationId)}
          variant="ghost"
          size="icon"
          className="-mr-2 -mt-2"
          aria-label={`Look at ${label}`}
        >
          <ArrowRight aria-hidden="true" />
        </ButtonLink>
      ) : ready ? null : (
        <Button size="sm" variant="secondary" onClick={() => goToCard("letter")}>
          Go to it
        </Button>
      )}
    </li>
  );
}

function MissingOne({ missing: { what, optional, how }, children }: { missing: Pack["missing"][number]; children: ReactNode }) {
  return (
    <li className="space-y-3 rounded-lg bg-fill p-4 ring-1 ring-line">
      <div className="space-y-1">
        {optional ? (
          <p className="text-sm font-medium text-fg">You could add {nameOf(what)}.</p>
        ) : (
          <CheckNote className="text-sm font-medium">The ad asks for {nameOf(what)}, which you don&apos;t have here.</CheckNote>
        )}
        <p className="text-xs leading-relaxed text-fg-muted">{how}</p>
      </div>
      {children}
    </li>
  );
}

/** What came of adding a document right here. */
function Added({ papers, applicationId }: { papers: Attachment[]; applicationId: string }) {
  const line = useRef<HTMLParagraphElement>(null);
  // The button they pressed is gone when nothing is missing any more.
  useEffect(() => {
    if (document.activeElement === document.body) line.current?.focus({ preventScroll: true });
  }, []);
  return (
    <p ref={line} tabIndex={-1} role="status" className="text-sm leading-relaxed text-fg outline-none">
      Added and picked:{" "}
      {papers.map(({ id, label }, index) => (
        <span key={id}>
          {index ? ", " : null}
          <Link href={pageOf(id, applicationId)} className={linkClasses}>
            {label}
          </Link>
        </span>
      ))}
      .
    </p>
  );
}

function Parts({ application, pack }: { application: ApplicationDetail; pack: Pack }) {
  const choose = useChoosePack(application.id);
  const download = useDownloadPack(application.id);
  const putIn = usePutInPack(application.id);
  // The demo takes no files.
  const inDemo = useInDemo();
  const [added, setAdded] = useState<Attachment[]>([]);
  // A document stays where it was when they came, or it would move away from under their hand.
  const [pickedBefore] = useState(() => pickedIn(pack).attachments);
  const adding = useAdding<Wanted>((papers, wanted) =>
    putIn.mutate({ added: papers, wanted }, { onSuccess: setAdded }),
  );
  useOnLeave(() => setAdded([]));

  const isSaved = application.stage === "saved";
  // A choice counts as soon as it's made.
  const picked = choose.isPending ? (choose.variables ?? suggestedIn(pack)) : pickedIn(pack);
  const going = pack.parts.filter(({ key, ready }) => ready && isPicked(picked, key));
  const [first, others] = inTwo(
    pack.parts,
    (part) =>
      part.suggested ||
      !isDocument(part) ||
      pickedBefore.includes(part.key) ||
      added.some(({ id }) => id === part.key),
  );
  const isFolded = others.length > FEW;
  const missing = isSaved ? pack.missing : [];
  const waits = pack.parts.some(({ key, ready }) => !ready && isPicked(picked, key));
  const isOurs = samePicks(picked, suggestedIn(pack));

  function pick(next: typeof picked) {
    // The same as ours goes on following the ad and the documents they add.
    choose.mutate(samePicks(next, suggestedIn(pack)) ? null : next);
  }

  /** For one of the things that are missing, or for none of them. */
  const addFor = (what?: Wanted): Adding => ({
    ...adding,
    progress: adding.what === what ? adding.progress : null,
    take: (files) => {
      setAdded([]);
      adding.take(files, what);
    },
  });

  const rows = (parts: PackPart[]) => (
    <ul className="divide-y divide-line">
      {parts.map((part) => (
        <PartRow
          key={part.key}
          part={part}
          applicationId={application.id}
          picked={isPicked(picked, part.key)}
          downloading={download.isPending && download.variables.only === part.key}
          onPick={(on) => pick(toggled(picked, part.key, on))}
          onDownload={() => download.mutate({ format: "pdf", only: part.key })}
        />
      ))}
    </ul>
  );
  const take = (format: "pdf" | "zip", label: string, primary: boolean) => {
    const busy = download.isPending && !download.variables.only && download.variables.format === format;
    return (
      <Button
        key={format}
        size="sm"
        variant={primary && isSaved && !waits ? "primary" : "secondary"}
        disabled={!going.length || busy}
        onClick={() => download.mutate({ format })}
      >
        {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Download aria-hidden="true" />}
        {label}
      </Button>
    );
  };
  const several = [
    take("zip", `${going.length} files in a ZIP`, !pack.one_file),
    take("pdf", "All in one PDF", Boolean(pack.one_file)),
  ];

  return (
    <div className="space-y-5">
      {rows(isFolded ? first : pack.parts)}
      {isFolded ? (
        <Fold className="text-sm" label={`${countOf(others.length, "more document")} that we'd leave out`}>
          {rows(others)}
        </Fold>
      ) : null}
      {missing.length ? (
        <ul className="space-y-3">
          {missing.map((each) => (
            <MissingOne key={each.what} missing={each}>
              {inDemo ? null : (
                <AddButton size="sm" adding={addFor(each.what)} disabled={adding.progress !== null}>
                  Add it
                </AddButton>
              )}
            </MissingOne>
          ))}
        </ul>
      ) : null}
      <AddingSays adding={adding} />
      {added.length ? <Added papers={added} applicationId={application.id} /> : null}
      {inDemo && isOurs ? null : (
        <div className="-ml-3 flex flex-wrap items-center">
          {inDemo ? null : (
            <AddButton size="sm" variant="ghost" adding={addFor()} disabled={adding.progress !== null}>
              Add a document
            </AddButton>
          )}
          {isOurs ? null : (
            <Button size="sm" variant="ghost" onClick={() => pick(suggestedIn(pack))}>
              Back to our suggestion
            </Button>
          )}
        </div>
      )}
      {pack.notes.length ? (
        <ul className="space-y-1.5">
          {pack.notes.map((note) => (
            <li key={note}>
              <CheckNote className="leading-relaxed">{note}</CheckNote>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="space-y-2.5 border-t border-line pt-5">
        <div className="flex flex-wrap items-center gap-2">
          {going.length > 1 ? (pack.one_file ? several.reverse() : several) : take("pdf", "Download the PDF", true)}
        </div>
        <p className="text-xs leading-relaxed text-fg-muted">
          {!going.length
            ? "Nothing is picked yet."
            : going.length === 1
              ? "The file has its proper name already."
              : pack.one_file
                ? "The ad wants one file, so take the PDF."
                : "Most forms take the files one by one: unpack the ZIP, or press a name above. One PDF is for an email, or for a form with room for a single file."}
        </p>
        <Problem error={choose.error ?? putIn.error ?? download.error} />
      </div>
    </div>
  );
}

/** What to send for this job, and all of it to download at once. */
export function PackCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  const { data: pack, error, refetch } = usePack(application.id);
  useScrollToHash(pack !== undefined);
  const { stage } = application;
  if (stage === "closed") return null;
  const isSaved = stage === "saved";
  const title = isSaved ? "What to send" : "Files for this job";
  const lines = pack ? linesOf(pack) : [];
  return (
    <Card id="pack" aria-labelledby={titleId} className="scroll-mt-24">
      {pack ? (
        <>
          <CardHeader
            id={titleId}
            title={title}
            description={isSaved ? askedFor(pack) : "Your letter, your CV, and what they may ask for later."}
            action={
              <Chip className="shrink-0">
                {countOf(pack.parts.filter(({ chosen, ready }) => chosen && ready).length, "file")}
              </Chip>
            }
          />
          {isSaved && lines.length ? (
            <Fold className="-mt-3 mb-5 text-xs" label="Where it says so">
              <ul className="space-y-2 border-l border-line pl-3 leading-relaxed text-fg-muted">
                {lines.map((line) => (
                  <li key={line} className="[overflow-wrap:anywhere]">
                    {line}
                  </li>
                ))}
              </ul>
            </Fold>
          ) : null}
          <Parts application={application} pack={pack} />
        </>
      ) : (
        <>
          <CardHeader id={titleId} title={title} />
          {error ? <LoadError error={error} onRetry={() => void refetch()} /> : <Skeleton className="h-40 rounded-lg" />}
        </>
      )}
    </Card>
  );
}
