"use client";

import { Search, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { inputClasses } from "@/components/ui/field";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { addJobHref, isAddress, siteOf } from "@/lib/adding";
import { cn } from "@/lib/cn";
import { LONGEST_SEARCH } from "@/lib/jobs";

/**
 * The search box keeps its own draft and sends it 300 ms after typing stops. When the address
 * bar changes for another reason (Clear all, the back button), the draft follows it. The address of
 * an ad is nothing to search for, so it offers to add that job instead.
 */
export function SearchBox({ value, onCommit }: { value: string; onCommit: (q: string) => void }) {
  const router = useRouter();
  const [draft, setDraft] = useState(value);
  const [seen, setSeen] = useState(value);
  const [sent, setSent] = useState(value);

  if (value !== seen) {
    setSeen(value);
    if (value !== sent) {
      setSent(value);
      setDraft(value);
    }
  }

  const address = isAddress(draft) ? draft.trim() : null;
  const words = draft.trim().slice(0, LONGEST_SEARCH);

  useEffect(() => {
    if (address || words === sent) return;
    const timer = setTimeout(() => {
      setSent(words);
      onCommit(words);
    }, 300);
    return () => clearTimeout(timer);
  }, [address, words, sent, onCommit]);

  function sendNow(next: string) {
    setSent(next);
    onCommit(next);
  }

  useOnLeave(() => {
    if (address) setDraft(sent);
  });

  return (
    <div className="space-y-2">
      <div className="relative">
        <Search
          className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-fg-muted"
          aria-hidden="true"
        />
        <input
          type="search"
          aria-label="Search jobs"
          placeholder="Search titles, skills or employers"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            if (address) router.push(addJobHref({ link: address }));
            else sendNow(words);
          }}
          // The browser's own cross would stand beside ours.
          className={cn(inputClasses, "h-11 pl-9 pr-9 [&::-webkit-search-cancel-button]:hidden")}
          // Long enough for the address of an ad.
          maxLength={2000}
        />
        {draft ? (
          <button
            type="button"
            onClick={() => {
              setDraft("");
              sendNow("");
            }}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-fg-muted hover:text-fg"
          >
            <X className="size-4" aria-hidden="true" />
            <span className="sr-only">Clear search</span>
          </button>
        ) : null}
      </div>
      <p role="status" className="text-sm text-fg-muted empty:hidden">
        {address ? (
          <>
            That&apos;s a link.{" "}
            <Link href={addJobHref({ link: address })} className="font-medium text-accent-text underline-offset-4 hover:underline">
              Add the job on {siteOf(address)}
            </Link>
          </>
        ) : null}
      </p>
    </div>
  );
}
