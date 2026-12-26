"use client";

import { useRef, useState } from "react";

import { useAttachment, useCoverPlaces } from "@/lib/api/attachments";
import type { AttachmentDetail, Spot } from "@/lib/api/client";
import { isUnder } from "@/lib/attachments";

/** How long it waits for the next arrow key before it saves. */
const A_MOMENT = 600;

/** The black bars of a document, which show at once and are saved right after. */
export function useBars(attachment: AttachmentDetail) {
  const cover = useCoverPlaces(attachment.id);
  // The page hears of a change a moment later than this does. In between, the bars would jump back.
  const { data: newest = attachment } = useAttachment(attachment.id);
  const [draft, setDraft] = useState<Spot[] | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const bars = draft ?? newest.bars;

  function change(next: Spot[], { later = false } = {}) {
    setDraft(next);
    window.clearTimeout(timer.current);
    // What the API answers takes over, and after a failure it's what was there before.
    const save = () => cover.mutate(next, { onSettled: () => setDraft((now) => (now === next ? null : now)) });
    if (later) timer.current = window.setTimeout(save, A_MOMENT);
    else save();
  }

  return {
    bars,
    change,
    /** What anyone could still read. */
    open: attachment.found.filter((spot) => !isUnder(spot, bars)),
    error: cover.error,
    saving: cover.isPending,
  };
}

export type Bars = ReturnType<typeof useBars>;
