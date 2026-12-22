"use client";

import { FileUp, LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState, type DragEvent } from "react";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { ApiError } from "@/lib/api/errors";
import { useUploadDocument } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { ACCEPTED_FILES, fileProblem } from "@/lib/documents";

/** Drop a CV here or choose one. It opens for checking as soon as it's stored. */
export function UploadBox() {
  const upload = useUploadDocument();
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const error =
    problem ??
    (upload.error instanceof ApiError
      ? upload.error.message
      : upload.error
        ? "Something went wrong. Try again."
        : null);
  // Stay busy until the next page has taken over.
  const busy = upload.isPending || upload.isSuccess;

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
        "flex flex-col items-center gap-4 rounded-xl border border-dashed px-5 py-10 text-center transition-colors",
        over ? "border-hue bg-hue/5" : "border-field bg-surface/50",
      )}
    >
      <span className="grid size-10 place-items-center rounded-lg bg-fill text-accent-text ring-1 ring-line">
        <FileUp className="size-5" aria-hidden="true" />
      </span>
      <div className="space-y-1">
        <h2 id="upload-title" className="font-semibold text-fg">
          Upload your CV
        </h2>
        <p className="max-w-md text-sm leading-relaxed text-fg-muted">
          Drop it here or choose a file. PDF or Word, up to 4 MB. Next you check what CareerPilot read
          from it, and only then does it become your profile.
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
      <Button onClick={() => input.current?.click()} disabled={busy}>
        {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        {busy ? "Storing your file" : "Choose a file"}
      </Button>
      <div role="alert">
        <FieldError>{error}</FieldError>
      </div>
    </section>
  );
}
