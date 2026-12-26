"use client";

import { useEffect, useRef, type RefObject } from "react";

/** How long something may take to come onto the page, in milliseconds. */
const SOON = 2_000;

/**
 * Moves the keyboard to something in `within` as soon as it's there. What someone has just saved comes onto the page a
 * moment before or after its form goes, and may take the place of what was there. If they've gone on to something else,
 * they stay where they are.
 */
export function useFocusSoon(within: RefObject<HTMLElement | null>): (selector: string) => void {
  const wanted = useRef<{ selector: string; until: number } | null>(null);

  useEffect(() => {
    if (wanted.current === null) return;
    const { selector, until } = wanted.current;
    const found = within.current?.querySelector<HTMLElement>(selector);
    const { activeElement } = document;
    if (Date.now() > until || (activeElement !== document.body && activeElement !== found)) wanted.current = null;
    else found?.focus();
  });

  return (selector) => {
    wanted.current = { selector, until: Date.now() + SOON };
  };
}
