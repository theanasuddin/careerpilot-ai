"use client";

import { ChevronDown, Download, LoaderCircle } from "lucide-react";
import { useEffect, useId, useRef } from "react";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import type { DocumentDetail, LineRange } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useDownloadDocument } from "@/lib/api/queries";
import { cn } from "@/lib/cn";

/**
 * The CV's own text next to the draft, so each entry can be compared with its source.
 * On wide screens it stays in view. On narrow ones it folds away.
 */
export function CvText({
  document,
  shown,
  open,
  onOpenChange,
}: {
  document: DocumentDetail;
  /** The lines to mark and scroll to. A new object scrolls again, even to the same lines. */
  shown: LineRange | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const id = useId();
  const download = useDownloadDocument();
  const panel = useRef<HTMLDivElement>(null);
  const firstLine = useRef<HTMLLIElement>(null);

  useEffect(() => {
    const box = panel.current;
    const line = firstLine.current;
    if (!shown || !box || !line) return;
    // Scroll only this panel. scrollIntoView would move the page as well.
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    box.scrollTo({ top: line.offsetTop - 48, behavior: smooth ? "smooth" : "auto" });
  }, [shown, open]);

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="overflow-hidden rounded-xl bg-surface/50 ring-1 ring-line lg:sticky lg:top-6 lg:flex lg:max-h-[calc(100dvh-3rem)] lg:flex-col"
    >
      <header className="flex items-center justify-between gap-3 px-4 py-3">
        <h2 id={`${id}-title`} className="text-sm font-semibold text-fg">
          <button
            type="button"
            onClick={() => onOpenChange(!open)}
            aria-expanded={open}
            aria-controls={`${id}-text`}
            className="inline-flex items-center gap-1.5 lg:pointer-events-none"
          >
            Your CV&apos;s text
            <ChevronDown
              className={cn("size-4 text-fg-muted transition-transform lg:hidden", open && "rotate-180")}
              aria-hidden="true"
            />
          </button>
        </h2>
        <Button variant="ghost" size="sm" onClick={() => download.mutate(document.id)} disabled={download.isPending}>
          {download.isPending ? (
            <LoaderCircle className="animate-spin" aria-hidden="true" />
          ) : (
            <Download aria-hidden="true" />
          )}
          Original
        </Button>
      </header>
      <div className="px-4 pb-3 empty:hidden" role="alert">
        <FieldError>{messageOf(download.error)}</FieldError>
      </div>
      <div
        id={`${id}-text`}
        ref={panel}
        tabIndex={0}
        role="region"
        aria-labelledby={`${id}-title`}
        className={cn(
          "relative max-h-[50dvh] overflow-y-auto border-t border-line py-3 lg:block lg:max-h-none lg:flex-1",
          !open && "hidden",
        )}
      >
        <ol className="text-xs leading-relaxed">
          {document.lines.map((line, index) => {
            const number = index + 1;
            const marked = shown !== null && number >= shown.first && number <= shown.last;
            return (
              <li
                key={number}
                ref={marked && number === shown.first ? firstLine : undefined}
                className={cn(
                  "flex gap-3 border-l-2 pl-2 pr-4",
                  marked ? "border-hue bg-hue/10 text-fg" : "border-transparent text-fg-muted",
                )}
              >
                <span className="w-7 shrink-0 select-none text-right font-mono tabular-nums opacity-60" aria-hidden="true">
                  {line ? number : ""}
                </span>
                <span className="min-h-5 min-w-0 [overflow-wrap:anywhere]">{line}</span>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
