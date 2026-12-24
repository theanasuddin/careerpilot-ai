"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Download, Ellipsis, FileText, Palette, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { DemoOr } from "@/components/demo/demo-or";
import { Button, ButtonLink } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Dotted } from "@/components/ui/dotted";
import { LoadError } from "@/components/ui/load-error";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import type { DocumentSummary } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useDeleteDocument, useDocuments, useDownloadDocument } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { fileSize, standing } from "@/lib/documents";
import { postedPhrase } from "@/lib/jobs";

import { CvList } from "./cv-list";
import { LetterList } from "./letter-list";
import { PrivacyNote } from "./privacy-note";
import { UploadBox } from "./upload-box";

const TONES = { success: "text-success", warning: "text-warning", muted: "text-fg-muted" };

function DocumentRow({ document }: { document: DocumentSummary }) {
  const [confirming, setConfirming] = useState(false);
  const download = useDownloadDocument();
  const remove = useDeleteDocument();
  const { label, tone } = standing(document);
  const facts = [
    document.pages ? `${document.pages} ${document.pages === 1 ? "page" : "pages"}` : null,
    fileSize(document.size_bytes),
    `added ${postedPhrase(document.created_at)}`,
  ].filter(Boolean);

  return (
    <li className="group relative flex items-start gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5">
      <FileText className="mt-0.5 size-5 shrink-0 text-fg-muted" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-1">
        <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
          {/* The whole row is the link's target. The menu sits above it. */}
          <Link href={`/documents/${document.id}`} className="after:absolute after:inset-0 after:rounded-xl">
            {document.file_name}
          </Link>
        </h3>
        <Dotted className="text-sm text-fg-muted">
          <span className={cn("font-medium", TONES[tone])}>{label}</span>
          {facts.join(", ")}
        </Dotted>
        <Problem error={download.error} />
      </div>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger asChild>
          <Button
            variant="ghost"
            size="icon"
            className="relative z-10 -mr-1 -mt-1"
            aria-label={`More for ${document.file_name}`}
          >
            <Ellipsis aria-hidden="true" />
          </Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={cn(menuContentClasses, "[&_svg]:size-4")}>
            <DropdownMenu.Item onSelect={() => download.mutate(document.id)} className={menuItemClasses}>
              <Download aria-hidden="true" />
              Download the file
            </DropdownMenu.Item>
            <DropdownMenu.Item onSelect={() => setConfirming(true)} className={menuItemClasses}>
              <Trash2 aria-hidden="true" />
              Delete
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <ConfirmDialog
        open={confirming}
        onOpenChange={(open) => {
          setConfirming(open);
          if (!open) remove.reset();
        }}
        title={`Delete ${document.file_name}?`}
        description="This deletes the file and the text read from it, and can't be undone. Your profile stays as it is."
        confirm="Delete"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() => remove.mutate(document.id, { onSuccess: () => setConfirming(false) })}
      />
    </li>
  );
}

export function DocumentsView() {
  const { data, isPending, error, refetch } = useDocuments();

  return (
    <>
      <PageHeader
        title="Documents"
        description="Your CVs and cover letters, for any job and for the ones you apply to."
        action={
          <ButtonLink href="/documents/design" variant="secondary">
            <Palette aria-hidden="true" />
            Choose a design
          </ButtonLink>
        }
      />
      <div className="space-y-6">
        <DemoOr
          demo={
            <p className="rounded-xl border border-dashed border-field bg-surface/50 px-5 py-8 text-center text-sm leading-relaxed text-fg-muted">
              With an account, this is where you upload your CV as PDF or Word. CareerPilot reads your
              jobs, studies and skills from it, and you check the result before it becomes your profile.
              The demo takes no files.
            </p>
          }
        >
          <UploadBox />
        </DemoOr>
        {isPending ? (
          <Skeleton className="h-20 rounded-xl" />
        ) : error ? (
          <LoadError error={error} onRetry={() => void refetch()} />
        ) : data.items.length ? (
          <section aria-labelledby="cvs-title" className="space-y-3">
            <h2 id="cvs-title" className="text-lg font-semibold text-fg">
              CVs you uploaded
            </h2>
            <ul className="space-y-3">
              {data.items.map((document) => (
                <DocumentRow key={document.id} document={document} />
              ))}
            </ul>
          </section>
        ) : null}
        <CvList />
        <LetterList />
        <PrivacyNote />
      </div>
    </>
  );
}
