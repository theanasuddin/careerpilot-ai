"use client";

import { Check, Copy } from "lucide-react";

import { DesignLink } from "@/components/design/design-link";
import { FileButtons } from "@/components/documents/file-buttons";
import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { Button } from "@/components/ui/button";
import type { WrittenText } from "@/lib/api/client";
import { useDownloadText } from "@/lib/api/texts";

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
  return (
    <FileButtons primary download={useDownloadText(letter.id, name)}>
      <CopyButton text={letter.body} label="Copy the text" />
      <DesignLink applicationId={applicationId} show="letter" />
    </FileButtons>
  );
}
