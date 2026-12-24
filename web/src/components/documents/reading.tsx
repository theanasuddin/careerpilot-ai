"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Check, LoaderCircle, ScanText, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { Chip } from "@/components/ui/chip";
import { CopyButton } from "@/components/ui/copy-button";
import { DialogPanel } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { DesignReading, DesignReadingInput } from "@/lib/api/client";
import { useDesignReading } from "@/lib/api/design";
import { readLabel } from "@/lib/design";

/** Shows what's left of a CV or a letter when software reads it, and copies it for a form. */
export function ReadingButton({ paper }: { paper: DesignReadingInput }) {
  const [open, setOpen] = useState(false);
  useOnLeave(() => setOpen(false));
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button size="sm" variant="ghost">
          <ScanText aria-hidden="true" />
          What software reads
        </Button>
      </Dialog.Trigger>
      <DialogPanel
        title="What software reads"
        description="Many employers' systems take the text out of your PDF and never see how it looks. This is what our own CV reader finds in it."
        className="max-w-2xl!"
      >
        <Reading paper={paper} />
      </DialogPanel>
    </Dialog.Root>
  );
}

function Reading({ paper }: { paper: DesignReadingInput }) {
  const { data, error, refetch } = useDesignReading(paper);
  if (error) {
    return (
      <div className="space-y-3">
        <Problem error={error} />
        <Button size="sm" variant="secondary" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!data) {
    return (
      <p role="status" className="flex items-center gap-2 text-sm text-fg-muted">
        <LoaderCircle className="size-4 shrink-0 animate-spin" aria-hidden="true" />
        Taking the text out of the PDF
      </p>
    );
  }
  return (
    <div className="space-y-5">
      <Parts parts={data.parts} />
      <div
        // It scrolls, so the arrow keys have to reach it.
        tabIndex={0}
        role="region"
        aria-label="The text in the PDF"
        className="max-h-[30dvh] overflow-y-auto rounded-lg bg-surface/50 p-4 font-mono text-xs leading-relaxed text-fg ring-1 ring-line [overflow-wrap:anywhere] [scrollbar-width:thin] sm:max-h-[38dvh]"
      >
        {data.text.split("\n").map((line, index) => (
          // What doesn't fit goes on further in, so that each line still begins at the edge.
          <p key={index} className="pl-4 -indent-4">
            {line || "\u00a0"}
          </p>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <CopyButton text={data.plain} label="Copy it as text" />
        <p className="text-sm text-fg-muted">For forms that want text instead of a file.</p>
      </div>
    </div>
  );
}

function Parts({ parts }: Pick<DesignReading, "parts">) {
  const all = parts.every(({ found, of }) => found === of);
  return (
    <div className="space-y-3">
      {all ? (
        <p className="flex items-center gap-1.5 text-sm text-fg">
          <Check className="size-4 shrink-0 text-success" aria-hidden="true" />
          All of it comes through.
        </p>
      ) : (
        <CheckNote>
          Some of it doesn&apos;t come through. LaTeX&apos;s typefaces may not have all of your letters. The Word file
          keeps them.
        </CheckNote>
      )}
      <ul aria-label="What it finds" className="flex flex-wrap gap-1.5">
        {parts.map((part) => (
          <li key={part.part}>
            {part.found === part.of ? (
              <Chip>
                <Check className="size-3 text-success" aria-hidden="true" />
                {readLabel(part)}
              </Chip>
            ) : (
              <Chip tone="warning">
                <TriangleAlert className="size-3" aria-hidden="true" />
                {readLabel(part)}
              </Chip>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
