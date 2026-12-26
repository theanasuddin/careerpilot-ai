"use client";

import { useEffect, useState } from "react";

import { useOnLeave } from "./use-on-leave";

/** How long a change can be taken back from the note at the bottom. */
const UNDO_MS = 10_000;

/** What was changed last, for as long as it can be taken back: a few seconds, and on this page. */
export function useUndoable<Change>() {
  const [last, setLast] = useState<Change | null>(null);
  useOnLeave(() => setLast(null));
  useEffect(() => {
    if (last === null) return;
    const timer = window.setTimeout(() => setLast(null), UNDO_MS);
    return () => window.clearTimeout(timer);
  }, [last]);
  return [last, setLast] as const;
}
