"use client";

import { useEffect } from "react";

import { onThisPage } from "@/lib/go-to";

/**
 * Go to the section named in the address, such as #skills. Sections that wait for data come
 * too late for the browser's own jump, so do it once they're `ready`.
 */
export function useScrollToHash(ready: boolean): void {
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (!ready || !id) return;
    onThisPage(id)?.scrollIntoView();
  }, [ready]);
}
