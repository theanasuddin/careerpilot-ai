"use client";

import { FileUp, LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState, type DragEvent } from "react";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { messageOf } from "@/lib/api/errors";
import { useUploadDocument } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { ACCEPTED_FILES, fileProblem } from "@/lib/documents";

/** Drop a CV here or choose one. It opens for checking as soon as it's stored. */
export function UploadBox({
  again,
}: {
  /** There's a profile already. Then few people need this, and it takes less room. */
  again: boolean;
}) {
  const upload = useUploadDocument();
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  // Stay busy until the next page has taken over.
  const busy = upload.isPending || upload.isSuccess;
  useOnLeave(() => {
    upload.reset();
    setProblem(null);
  });

  function send(file: File | undefined) {
    if (!file || busy) return;
    upload.reset();
    const found = fileProblem(file);
    setProblem(found);
    if (found) return;
    upload.mutate(file, { onSuccess: (document) => router.push(`/documents/${document.id}`) });
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    send(event.dataTransfer.files[0]);
  }

  return (
    <section
      id="upload"
      aria-labelledby="upload-title"
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
      }}
      onDrop={onDrop}
      className={cn(
        "flex scroll-mt-24 gap-4 rounded-xl border border-dashed transition-colors",
        again ? "flex-wrap items-center p-4 md:px-5" : "flex-col items-center px-5 py-10 text-center",
        over ? "border-hue bg-hue/5" : "border-field bg-surface/50",
      )}
    >
      {again ? (
        <FileUp className="size-5 shrink-0 self-start text-fg-muted" aria-hidden="true" />
      ) : (
        <span className="grid size-10 place-items-center rounded-lg bg-fill text-accent-text ring-1 ring-line">
          <FileUp className="size-5" aria-hidden="true" />
        </span>
      )}
      <div className={cn("space-y-1", again && "min-w-0 flex-1 basis-60")}>
        <h2 id="upload-title" className="font-semibold leading-snug text-fg">
          {again ? "Upload a newer CV" : "Upload your CV"}
        </h2>
        <p className={cn("text-sm text-fg-muted", !again && "max-w-md leading-relaxed")}>
          {again
            ? "Drop it here or choose a file. PDF or Word, up to 4 MB. You check what CareerPilot read from it before it replaces your profile."
            : "Drop it here or choose a file. PDF or Word, up to 4 MB. Next you check what CareerPilot read from it, and only then does it become your profile."}
        </p>
      </div>
      <input
        ref={input}
        type="file"
        accept={ACCEPTED_FILES}
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          send(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      <Button variant={again ? "secondary" : "primary"} onClick={() => input.current?.click()} disabled={busy}>
        {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        {busy ? "Storing your file" : "Choose a file"}
      </Button>
      <div role="alert" className={cn(again && "w-full empty:hidden")}>
        <FieldError>{problem ?? messageOf(upload.error)}</FieldError>
      </div>
    </section>
  );
}
