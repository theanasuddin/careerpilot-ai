"use client";

import { useEffect } from "react";

/**
 * Go to the section named in the address, such as #skills. Sections that wait for data come
 * too late for the browser's own jump, so do it once they're `ready`.
 */
export function useScrollToHash(ready: boolean): void {
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (!ready || !id) return;
    // Pages someone left stay in the document, hidden, and may have a section of that name too.
    const named = [...document.querySelectorAll(`#${CSS.escape(id)}`)];
    named.find((element) => element.getClientRects().length > 0)?.scrollIntoView();
  }, [ready]);
}
