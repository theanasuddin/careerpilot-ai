"use client";

import { useEffect } from "react";

/**
 * Go to the section named in the address, such as #skills. Sections that wait for data come
 * too late for the browser's own jump, so do it once they're `ready`.
 */
export function useScrollToHash(ready: boolean): void {
  useEffect(() => {
    if (!ready || !window.location.hash) return;
    document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [ready]);
}
