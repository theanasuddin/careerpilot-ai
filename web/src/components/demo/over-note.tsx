"use client";

import { useSearchParams } from "next/navigation";

/** For someone whose copy was deleted while they were looking at it. */
export function OverNote() {
  if (!useSearchParams().has("over")) return null;
  return (
    <p role="status" className="mb-8 rounded-lg bg-surface px-4 py-3 text-sm text-fg ring-1 ring-line">
      Your copy of the demo has had its day. You can open a new one.
    </p>
  );
}
