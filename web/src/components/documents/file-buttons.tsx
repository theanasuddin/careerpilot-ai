"use client";

import type { UseMutationResult } from "@tanstack/react-query";
import { Download, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";
import { Problem } from "@/components/ui/problem";
import type { FileFormat } from "@/lib/api/files";

const FORMATS: { format: FileFormat; label: string; long: string }[] = [
  { format: "pdf", label: "PDF", long: "Download PDF" },
  { format: "word", label: "Word", long: "Download for Word" },
  { format: "latex", label: "LaTeX", long: "Download LaTeX" },
];

/** A CV or a letter to take along: as a PDF, in Word, or the LaTeX behind the PDF. */
export function FileButtons({
  download,
  primary,
  text,
  children,
}: {
  download: UseMutationResult<void, Error, FileFormat>;
  /** Whether taking it along is the next thing to do. */
  primary?: boolean;
  /** The words alone, for whoever wants to paste them. */
  text?: string;
  /** What else can be done with it, in quiet buttons. */
  children?: ReactNode;
}) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          {FORMATS.map(({ format, label, long }, index) => (
            <Button
              key={format}
              size="sm"
              variant={primary && !index ? "primary" : "secondary"}
              disabled={download.isPending}
              aria-label={long}
              onClick={() => download.mutate(format)}
            >
              {download.isPending && download.variables === format ? (
                <LoaderCircle className="animate-spin" aria-hidden="true" />
              ) : (
                <Download aria-hidden="true" />
              )}
              {label}
            </Button>
          ))}
          {text === undefined ? null : <CopyButton text={text} label="Copy the text" />}
        </div>
        {/* In a line of their own, their icons stand right below the edge of the others. */}
        {children ? <div className="-ml-3 flex flex-wrap items-center">{children}</div> : null}
      </div>
      <Problem error={download.error} />
    </div>
  );
}
