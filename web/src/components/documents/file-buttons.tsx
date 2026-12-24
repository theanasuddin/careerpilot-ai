"use client";

import type { UseMutationResult } from "@tanstack/react-query";
import { Download, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import type { FileFormat } from "@/lib/save-file";

const FORMATS: { format: FileFormat; label: string; long: string }[] = [
  { format: "pdf", label: "Download PDF", long: "Download PDF" },
  { format: "word", label: "Word", long: "Download for Word" },
  { format: "latex", label: "LaTeX", long: "Download LaTeX" },
];

/** A CV or a letter to take along: as a PDF, in Word, or the LaTeX behind the PDF. */
export function FileButtons({
  download,
  primary,
  children,
}: {
  download: UseMutationResult<void, Error, FileFormat>;
  /** Whether taking it along is the next thing to do. */
  primary?: boolean;
  /** What else can be done with it. */
  children?: ReactNode;
}) {
  return (
    <div className="space-y-2">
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
        {children}
      </div>
      <Problem error={download.error} />
    </div>
  );
}
