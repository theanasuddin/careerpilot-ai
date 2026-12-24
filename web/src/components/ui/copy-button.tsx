"use client";

import { Check, Copy } from "lucide-react";

import { useSavedFlash } from "@/components/forms/use-saved-flash";

import { Button } from "./button";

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
