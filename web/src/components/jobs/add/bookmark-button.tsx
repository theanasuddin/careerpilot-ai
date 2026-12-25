"use client";

import { Bookmark } from "lucide-react";
import { useCallback, useState } from "react";

import { useShortcutLabel } from "@/components/shell/use-shortcut-label";
import { useClientValue } from "@/components/ui/use-client-value";
import { bookmarkAddress } from "@/lib/bookmark";
import { SITE } from "@/lib/site";

const where = () => window.location.origin;

/** To be dragged to the bookmarks bar. Pressed here it only says how, or gives its address to people
 * who can't drag. */
export function BookmarkButton() {
  const origin = useClientValue(where, SITE);
  const showsTheBar = useShortcutLabel("Ctrl+Shift+B", "⌘⇧B");
  const [help, setHelp] = useState<"none" | "asked" | "copied" | "refused">("none");
  // React doesn't let code into an href, and here it's meant to be there.
  const withCode = useCallback(
    (link: HTMLAnchorElement | null) => link?.setAttribute("href", bookmarkAddress(origin)),
    [origin],
  );

  async function copy() {
    try {
      await navigator.clipboard.writeText(bookmarkAddress(origin));
      setHelp("copied");
    } catch {
      setHelp("refused");
    }
  }

  return (
    <div className="space-y-3">
      <p>
        Drag this button to your bookmarks bar. Press it on the page of an ad, and the ad opens here, also from sites
        that turn programs away. On LinkedIn and JobTeaser, select the text of the ad first.
      </p>
      <a
        ref={withCode}
        role="button"
        tabIndex={0}
        onClick={(event) => {
          event.preventDefault();
          setHelp("asked");
        }}
        className="inline-flex h-9 cursor-grab items-center gap-2 rounded-md border border-dashed border-field bg-fill px-3 text-sm font-medium text-fg hover:border-fg-muted active:cursor-grabbing"
      >
        <Bookmark className="size-4 text-accent-text" aria-hidden="true" />
        Add to Landswell
      </a>
      <p role="status" className="empty:hidden">
        {help === "asked" ? (
          <>
            Drag it up to the bar, which {showsTheBar} shows. Or{" "}
            <button type="button" onClick={copy} className="text-accent-text underline-offset-4 hover:underline">
              copy its address
            </button>{" "}
            and use that for a new bookmark.
          </>
        ) : help === "copied" ? (
          "Copied. Make a new bookmark and paste this as its address."
        ) : help === "refused" ? (
          "Your browser didn't let us copy it. Right-click the button and copy its link."
        ) : null}
      </p>
    </div>
  );
}
