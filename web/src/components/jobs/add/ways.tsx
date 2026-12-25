import { Bookmark, ClipboardPaste, ImageIcon, Link2, Share2, type LucideIcon } from "lucide-react";
import { useId, type ReactNode } from "react";

import { useClientValue } from "@/components/ui/use-client-value";
import { cn } from "@/lib/cn";

import { BookmarkButton } from "./bookmark-button";

function Way({
  icon: Icon,
  title,
  className,
  children,
}: {
  icon: LucideIcon;
  title: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <li className={cn("flex gap-3", className)}>
      <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-fill text-accent-text ring-1 ring-line">
        <Icon className="size-4" aria-hidden="true" />
      </span>
      <div className="min-w-0 space-y-1">
        <h3 className="text-sm font-medium text-fg">{title}</h3>
        <div className="text-sm leading-relaxed text-fg-muted">{children}</div>
      </div>
    </li>
  );
}

/** Which way works for which ad. */
export function Ways({ inDemo }: { inDemo: boolean }) {
  const id = useId();
  const onAndroid = useClientValue(() => /Android/i.test(navigator.userAgent), false);
  return (
    <section aria-labelledby={id} className="space-y-5">
      <h2 id={id} className="text-sm font-semibold text-fg">
        What you can add
      </h2>
      <ul className="grid gap-6 sm:grid-cols-2 xl:grid-cols-1">
        <Way icon={Link2} title="A link">
          {inDemo
            ? "To an ad on nearly any site. The demo doesn't open links, so this needs an account."
            : "To an ad on an employer's own site or a job board. On Greenhouse, Lever, Ashby, Recruitee and Teamtailor, the employer's other openings come along."}
        </Way>
        <Way icon={ClipboardPaste} title="The text">
          LinkedIn, JobTeaser, Duunitori and some others don&apos;t let programs in. Copy the whole ad there and
          paste it here.
        </Way>
        <Way icon={ImageIcon} title="A file or a screenshot">
          {inDemo
            ? "A PDF, a Word file or a saved page. Pictures are read by a model, which needs an account."
            : "A PDF, a Word file or a saved page. From a screenshot or a photo a model copies the words, and you compare them with the picture."}
        </Way>
        <Way icon={Bookmark} title="The page you have open" className="hidden pointer-fine:flex">
          <BookmarkButton />
        </Way>
        {onAndroid ? (
          <Way icon={Share2} title="From other apps">
            Put Landswell on your home screen from your browser&apos;s menu. Then it&apos;s in the Share menu of your
            other apps and takes links, texts and screenshots.
          </Way>
        ) : null}
      </ul>
    </section>
  );
}
