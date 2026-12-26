"use client";

import { ArrowLeft, Download, LoaderCircle, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dotted } from "@/components/ui/dotted";
import { LoadError } from "@/components/ui/load-error";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useAttachment, useDownloadAttachment } from "@/lib/api/attachments";
import type { AttachmentDetail } from "@/lib/api/client";
import { sizeLabel } from "@/lib/attachments";
import { goTo } from "@/lib/go-to";

import { DeleteAttachment } from "./attachment-menu";
import { FactsCard } from "./facts-card";
import { MisplacedCard } from "./misplaced-card";
import { PagesCard } from "./pages-card";
import { PrivateCard } from "./private-card";
import { useBars } from "./use-bars";
import { WhatItIs } from "./what-it-is";

function Detail({ attachment }: { attachment: AttachmentDetail }) {
  const router = useRouter();
  const download = useDownloadAttachment(attachment.id);
  const bars = useBars(attachment);
  const pages = useRef<HTMLElement>(null);
  const [drawing, setDrawing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  useOnLeave(() => setDrawing(false));

  function draw(next: boolean) {
    setDrawing(next);
    // Where the pages stand below the cards, they have to come up first.
    const { top = 0 } = pages.current?.getBoundingClientRect() ?? {};
    if (next && top > window.innerHeight / 2) goTo(null, { section: pages.current });
  }

  // With an identity code in it, this matters more than what it says for the profile.
  const covering = <PrivateCard attachment={attachment} bars={bars} drawing={drawing} onDraw={draw} />;

  return (
    <div data-wide className="space-y-8">
      <title>{`${attachment.label} | Documents | Landswell`}</title>
      <header className="space-y-5">
        <div className="min-w-0 space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{attachment.label}</h1>
          <Dotted className="text-sm text-fg-muted">
            {attachment.name}
            {sizeLabel(attachment)}
          </Dotted>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={download.isPending} onClick={() => download.mutate()}>
            {download.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              <Download aria-hidden="true" />
            )}
            Download the PDF
          </Button>
          <Button variant="ghost" onClick={() => setDeleting(true)}>
            <Trash2 aria-hidden="true" />
            Delete
          </Button>
        </div>
        <Problem error={download.error} />
      </header>
      <MisplacedCard attachment={attachment} onDelete={() => setDeleting(true)} />
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        {/* On a phone the pages come last: people know what they look like. */}
        <div className="min-w-0 max-lg:order-last">
          <PagesCard ref={pages} attachment={attachment} bars={bars} drawing={drawing} />
        </div>
        <div className="min-w-0 space-y-6">
          <WhatItIs attachment={attachment} />
          {attachment.found.length ? covering : null}
          {attachment.is_read && attachment.kind !== "other" ? <FactsCard attachment={attachment} /> : null}
          {attachment.found.length ? null : covering}
        </div>
      </div>
      <DeleteAttachment
        attachment={attachment}
        open={deleting}
        onOpenChange={setDeleting}
        onDeleted={() => router.push("/documents#attachments")}
      />
    </div>
  );
}

/** One certificate, diploma, reference or work sample. */
export function AttachmentView({
  id,
  applicationId,
}: {
  id: string;
  /** The one they were getting ready when they came here. */
  applicationId?: string;
}) {
  const { data: attachment, isPending, error, refetch } = useAttachment(id);
  return (
    <article className="space-y-6">
      <Link
        href={applicationId ? `/applications/${applicationId}#pack` : "/documents#attachments"}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        {applicationId ? "Back to the application" : "Back to documents"}
      </Link>
      {isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      ) : error && !attachment ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <Detail key={attachment.id} attachment={attachment} />
      )}
    </article>
  );
}
