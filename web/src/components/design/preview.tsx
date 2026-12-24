"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Check, LoaderCircle, ZoomIn } from "lucide-react";
import Link from "next/link";
import { useState, type CSSProperties, type ReactNode } from "react";

import { FileButtons } from "@/components/documents/file-buttons";
import { ReadingButton } from "@/components/documents/reading";
import { NoticedLink } from "@/components/profile/noticed-link";
import { DialogPanel } from "@/components/ui/dialog";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { Design, DesignPreview, DesignPreviewInput } from "@/lib/api/client";
import { useDownloadCv } from "@/lib/api/cvs";
import { cn } from "@/lib/cn";
import type { Shown } from "@/lib/design";
import { paperName } from "@/lib/paper";

/** How wide the paper is for its height. */
const RATIOS: Record<Design["paper"], number> = { a4: 210 / 297, letter: 8.5 / 11 };
const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** Room for a page. On a large screen all of it is in sight, with the buttons below. */
export function PageRoom({ paper, children }: { paper: Design["paper"]; children: ReactNode }) {
  return (
    <div
      style={{ "--ratio": RATIOS[paper] } as CSSProperties}
      className="relative mx-auto w-full lg:max-w-[max(20rem,calc((100dvh-18rem)*var(--ratio)))]"
    >
      {children}
    </div>
  );
}

/** What the preview is doing, or how the document came out. */
export function PreviewStatus({ working, saved, children }: { working: boolean; saved: boolean; children: ReactNode }) {
  return (
    <p role="status" className="flex items-center gap-2 text-right text-sm text-fg-muted">
      {working ? (
        <>
          <LoaderCircle className="size-4 shrink-0 animate-spin" aria-hidden="true" />
          Setting it in type
        </>
      ) : (
        <>
          {saved ? (
            <span className="inline-flex items-center gap-1.5 text-success">
              <Check className="size-4 shrink-0" aria-hidden="true" />
              <span className="max-sm:sr-only">Saved</span>
            </span>
          ) : null}
          {children}
        </>
      )}
    </p>
  );
}

/** The document the way it comes out. A press shows it larger. */
export function Pages({
  preview: { pages, title },
  show,
  working,
}: {
  preview: DesignPreview;
  show: Shown;
  working: boolean;
}) {
  const [closer, setCloser] = useState(false);
  useOnLeave(() => setCloser(false));
  const what = show === "cv" ? "CV" : "letter";
  const pictures = pages.map((picture, index) => (
    // The API draws them for this page, so there's nothing to make smaller.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      key={index}
      src={`data:image/png;base64,${picture}`}
      alt={pages.length > 1 ? `Page ${index + 1} of the ${what}` : `The ${what}`}
      className="block w-full rounded-sm bg-white shadow-xl ring-1 ring-line"
    />
  ));

  return (
    <>
      <div className="max-lg:hidden">
        <HairlineFrame short />
      </div>
      <div className="group relative rounded-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue">
        <div className="max-h-[40dvh] overflow-y-auto overscroll-contain rounded-sm [scrollbar-width:thin] lg:max-h-[max(28rem,calc(100dvh-18rem))]">
          {/* In here, so the arrow keys can move the pages. Their edge would cut off its outline. */}
          <button
            type="button"
            aria-label="Look closer"
            onClick={() => setCloser(true)}
            className="block w-full cursor-zoom-in focus-visible:outline-none"
          >
            {/* Most of the time it's done before anyone would notice. */}
            <span className={cn("block space-y-3 transition-opacity", working && "opacity-50 delay-500")}>
              {pictures}
            </span>
          </button>
        </div>
        <span className="pointer-events-none absolute bottom-3 right-3 grid size-8 place-items-center rounded-md bg-fill text-fg opacity-0 shadow-md ring-1 ring-line transition-opacity group-hover:opacity-100 group-has-[:focus-visible]:opacity-100 pointer-coarse:opacity-100">
          <ZoomIn className="size-4" aria-hidden="true" />
        </span>
      </div>
      <Dialog.Root open={closer} onOpenChange={setCloser}>
        <DialogPanel title={title} className="top-[4dvh]! max-h-[92dvh]! max-w-4xl!">
          <div className="overflow-x-auto">
            <div className="w-[200%] space-y-4 sm:w-full">{pictures}</div>
          </div>
        </DialogPanel>
      </Dialog.Root>
    </>
  );
}

/** Whose it is, and where it goes from here. */
export function TakeAlong({
  preview: { application, example, title },
  wanted,
}: {
  preview: DesignPreview;
  /** What the preview shows. */
  wanted: DesignPreviewInput;
}) {
  const { show } = wanted;
  const download = useDownloadCv(application, paperName(title));
  if (example) {
    return show === "cv" ? (
      <p>
        This is Mira Lind, who&apos;s made up. Your own CV shows here once there&apos;s something on{" "}
        <Link href="/profile" className={linkClasses}>
          your profile
        </Link>
        .
      </p>
    ) : (
      <p>
        This letter is made up. Yours shows here once you have one for a job on{" "}
        <Link href="/applications" className={linkClasses}>
          your board
        </Link>
        .
      </p>
    );
  }
  if (show === "cv") {
    return (
      <FileButtons download={download}>
        <NoticedLink />
        <ReadingButton paper={wanted} />
      </FileButtons>
    );
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <p>
        {title}.{" "}
        <Link href={`/applications/${application}`} className={linkClasses}>
          Go to this letter
        </Link>
      </p>
      <span className="-ml-3">
        <ReadingButton paper={wanted} />
      </span>
    </div>
  );
}
