"use client";

import { ArrowLeft, Printer } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";

import { Sheet } from "./sheet";

/**
 * A page that's there to be printed. The print window opens by itself once there's something to
 * print, and what's around the sheet stays off the paper.
 */
export function PrintFrame({
  name,
  back,
  backLabel = "Back to the application",
  error,
  onRetry,
  notReady,
  children,
}: {
  /** The browser suggests it as the name of the PDF. Null while it's loading. */
  name: string | null;
  /** The page it belongs to. */
  back: string;
  backLabel?: string;
  error: unknown;
  onRetry: () => void;
  /** Why there's nothing to print yet. */
  notReady?: string;
  children: ReactNode;
}) {
  const ready = Boolean(children) && !error && !notReady && name !== null;
  const opened = useRef(false);

  useEffect(() => {
    if (!ready || opened.current) return;
    opened.current = true;
    void document.fonts.ready.then(() => window.print());
  }, [ready]);

  return (
    <main className="mx-auto max-w-[calc(21cm+2.5rem)] px-5 py-8 md:py-10 print:max-w-none print:p-0">
      {name ? <title>{name}</title> : null}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 print:hidden">
        <Link
          href={back}
          className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
        >
          <ArrowLeft className="size-4" aria-hidden="true" />
          {backLabel}
        </Link>
        {ready ? (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <p className="text-sm text-fg-muted">For a PDF, choose &ldquo;Save as PDF&rdquo; as the printer.</p>
            <Button size="sm" onClick={() => window.print()}>
              <Printer aria-hidden="true" />
              Print or save as PDF
            </Button>
          </div>
        ) : null}
      </div>
      {error ? (
        <LoadError error={error} onRetry={onRetry} />
      ) : notReady ? (
        <p className="text-fg">{notReady}</p>
      ) : ready ? (
        children
      ) : (
        <Sheet>
          <div className="space-y-3" aria-hidden="true">
            <Skeleton className="h-8 w-1/2 bg-black/10!" />
            <Skeleton className="h-3 w-3/4 bg-black/10!" />
            <Skeleton className="mt-10 h-64 bg-black/10!" />
          </div>
        </Sheet>
      )}
    </main>
  );
}
