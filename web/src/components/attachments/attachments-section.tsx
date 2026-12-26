"use client";

import { FileUp } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type DragEvent } from "react";

import { DemoOr } from "@/components/demo/demo-or";
import { Dotted } from "@/components/ui/dotted";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { countOf } from "@/lib/agent";
import { useAttachments, useDownloadAttachment } from "@/lib/api/attachments";
import type { Attachment } from "@/lib/api/client";
import { joined, SHOWS, sizeLabel } from "@/lib/attachments";
import { cn } from "@/lib/cn";
import { fileSize } from "@/lib/documents";

import { AddButton, AddingSays } from "./adding";
import { AttachmentMenu } from "./attachment-menu";
import { KindIcon } from "./kind-icon";
import { useAdding } from "./use-adding";

/** The one thing to look at, or null, which gets no dot in front of it. */
function standingOf({ shows, kind, checked, offers }: Attachment) {
  if (shows.length) {
    return <span className="font-medium text-warning">Shows {joined(shows.map((each) => SHOWS[each]))}</span>;
  }
  if (kind === "other" && !checked) return <span className="font-medium text-warning">Say what it is</span>;
  if (offers) return <span className="font-medium text-fg">{countOf(offers, "thing")} for your profile</span>;
  return null;
}

function Row({ attachment, isNew }: { attachment: Attachment; isNew: boolean }) {
  const download = useDownloadAttachment(attachment.id);
  return (
    <li
      className={cn(
        "group relative flex items-start gap-4 rounded-xl p-4 ring-1 transition-colors hover:bg-surface hover:ring-hue/50 md:px-5",
        isNew ? "bg-surface ring-hue/40" : "bg-surface/50 ring-line",
      )}
    >
      <KindIcon kind={attachment.kind} className="mt-0.5 size-5 shrink-0 text-fg-muted" />
      <div className="min-w-0 flex-1 space-y-1">
        <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
          <Link
            href={`/documents/attachments/${attachment.id}`}
            className="after:absolute after:inset-0 after:rounded-xl"
          >
            {attachment.label}
          </Link>
        </h3>
        <Dotted className="text-sm text-fg-muted">
          {standingOf(attachment)}
          {attachment.name}
          {sizeLabel(attachment)}
        </Dotted>
        <Problem error={download.error} />
      </div>
      <AttachmentMenu attachment={attachment} onDownload={() => download.mutate()} />
    </li>
  );
}

const WHAT = "Work certificates, diplomas, transcripts, reference letters and work samples.";

function AddBox({ first, onAdded }: { first: boolean; onAdded: (added: Attachment[]) => void }) {
  const adding = useAdding(onAdded);
  const [over, setOver] = useState(false);

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    adding.take([...event.dataTransfer.files]);
  }

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
      }}
      onDrop={onDrop}
      className={cn(
        "space-y-4 rounded-xl border border-dashed p-4 transition-colors md:px-5",
        over ? "border-hue bg-hue/5" : "border-field bg-surface/50",
      )}
    >
      <div className="flex flex-wrap items-center gap-4">
        <FileUp className="size-5 shrink-0 self-start text-fg-muted" aria-hidden="true" />
        <div className="min-w-0 flex-1 basis-60 space-y-1">
          <h3 className="font-semibold leading-snug text-fg">{first ? "Add what else you have" : "Add another one"}</h3>
          <p className="text-sm leading-relaxed text-fg-muted">
            {first ? `${WHAT} Landswell sorts them, names each file properly, and tells you which ones a job needs. ` : null}
            <span className="hidden pointer-fine:inline">Drop PDFs or photos here, or choose them.</span>
            <span className="pointer-fine:hidden">Choose PDFs, or take a photo of each page.</span>
          </p>
        </div>
        <AddButton adding={adding}>Choose files</AddButton>
      </div>
      <AddingSays adding={adding} />
    </div>
  );
}

/** What can go along with an application, next to the letter and the CV. */
export function AttachmentsSection() {
  const { data, error } = useAttachments();
  const router = useRouter();
  const [added, setAdded] = useState<string[]>([]);
  useOnLeave(() => setAdded([]));

  function onAdded(attachments: Attachment[]) {
    setAdded(attachments.map(({ id }) => id));
    // With one, there's something to look at. Several are easier to go through from the list.
    if (attachments.length === 1) router.push(`/documents/attachments/${attachments[0].id}`);
  }

  return (
    <section id="attachments" aria-labelledby="attachments-title" className="scroll-mt-24 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="attachments-title" className="text-lg font-semibold text-fg">
          Certificates, diplomas and more
        </h2>
        {data?.items.length ? (
          <p className="text-sm text-fg-muted">
            {countOf(data.items.length, "document")}, {fileSize(data.bytes_used)} of{" "}
            {Math.round(data.bytes_at_most / 1_000_000)} MB
          </p>
        ) : null}
      </div>
      <p role="status" className="sr-only">
        {added.length > 1 ? `${added.length} documents added.` : ""}
      </p>
      {data?.items.length ? (
        <ul className="space-y-3">
          {data.items.map((attachment) => (
            <Row key={attachment.id} attachment={attachment} isNew={added.includes(attachment.id)} />
          ))}
        </ul>
      ) : null}
      {error ? <Problem error={error} /> : null}
      {!data && !error ? <Skeleton className="h-28 rounded-xl" /> : null}
      <DemoOr
        demo={
          <p className="rounded-xl border border-dashed border-field bg-surface/50 px-5 py-6 text-sm leading-relaxed text-fg-muted">
            With an account, this is where you add your own: PDFs, or photos of the pages. Landswell sorts
            them, names each file properly, and tells you which ones a job needs. The demo takes no files.
          </p>
        }
      >
        <AddBox first={data?.items.length === 0} onAdded={onAdded} />
      </DemoOr>
    </section>
  );
}
