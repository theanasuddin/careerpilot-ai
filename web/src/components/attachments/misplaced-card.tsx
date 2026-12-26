"use client";

import { Info } from "lucide-react";
import type { ReactNode } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import { useSayWhatItIs } from "@/lib/api/attachments";
import type { AttachmentDetail } from "@/lib/api/client";

type Place = NonNullable<AttachmentDetail["looks_like"]>;

const WORDS: Record<Place, { title: string; says: ReactNode; keep: string }> = {
  cv: {
    title: "This looks like a CV",
    says: "Upload it as your CV, and Landswell reads your jobs, studies and skills from it. For each application it makes a CV by itself, so there's no need to attach this one.",
    keep: "It's something else",
  },
  letter: {
    title: "This looks like a letter of yours",
    says: "It can help in another place: under \"How you write\", Landswell learns from it what your letters should sound like.",
    keep: "It's something else",
  },
  identity: {
    title: "This looks like a passport or an identity card",
    says: "No employer needs it with an application. If one asks for a copy, wait until you have the job. It's safest to delete it here.",
    keep: "Keep it anyway",
  },
};

/** Something that has a better place than this one. */
export function MisplacedCard({ attachment, onDelete }: { attachment: AttachmentDetail; onDelete: () => void }) {
  const save = useSayWhatItIs(attachment.id);
  if (!attachment.looks_like) return null;
  const { title, says, keep } = WORDS[attachment.looks_like];
  const { kind, title: about, issuer, issued_on } = attachment;
  return (
    <Card className="space-y-4" role="status">
      <div className="flex items-start gap-3">
        <Info className="mt-0.5 size-5 shrink-0 text-warning" aria-hidden="true" />
        <div className="space-y-1">
          <h2 className="font-semibold leading-snug text-fg">{title}</h2>
          <p className="max-w-prose text-sm leading-relaxed text-fg-muted">{says}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {attachment.looks_like === "cv" ? (
          <ButtonLink size="sm" href="/documents#upload">
            Upload it there
          </ButtonLink>
        ) : attachment.looks_like === "letter" ? (
          <ButtonLink size="sm" href="/documents/writing">
            Go to &quot;How you write&quot;
          </ButtonLink>
        ) : (
          <Button size="sm" onClick={onDelete}>
            Delete it
          </Button>
        )}
        <Button
          size="sm"
          variant="secondary"
          disabled={save.isPending}
          onClick={() => save.mutate({ kind, title: about, issuer, issued_on })}
        >
          {keep}
        </Button>
      </div>
      <Problem error={save.error} />
    </Card>
  );
}
