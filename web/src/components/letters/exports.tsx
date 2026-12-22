"use client";

import { Check, Copy, Download, LoaderCircle, Printer } from "lucide-react";

import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { Button, buttonClasses } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import type { WrittenText } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useDownloadWord } from "@/lib/api/texts";

/** Puts a text on the clipboard, and says so for a moment. */
export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [copied, flashCopied] = useSavedFlash(2_500);
  return (
    <Button size="sm" variant="secondary" onClick={() => void navigator.clipboard.writeText(text).then(flashCopied)}>
      {copied ? <Check className="text-success" aria-hidden="true" /> : <Copy aria-hidden="true" />}
      {copied ? "Copied" : label}
    </Button>
  );
}

/** Ways to take an approved letter to where it's needed. */
export function Exports({ applicationId, letter, name }: { applicationId: string; letter: WrittenText; name: string }) {
  const word = useDownloadWord(letter.id, name);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" disabled={word.isPending} onClick={() => word.mutate()}>
          {word.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Download aria-hidden="true" />}
          Download for Word
        </Button>
        <a
          href={`/print/letters/${applicationId}`}
          target="_blank"
          rel="noopener"
          className={buttonClasses("secondary", "sm")}
        >
          <Printer aria-hidden="true" />
          Print or save as PDF
          <span className="sr-only">(opens in a new tab)</span>
        </a>
        <CopyButton text={letter.body} label="Copy the text" />
      </div>
      <FieldError>{messageOf(word.error)}</FieldError>
    </div>
  );
}
