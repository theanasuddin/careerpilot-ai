"use client";

import { useCallback, useEffect, useState, type RefObject } from "react";

/**
 * Takes someone to the first thing that needs fixing, which in a long form can be far from the
 * button they pressed.
 *
 * Call what this returns after marking what's wrong. Fields are found by `aria-invalid`, and
 * anything else by `data-problem`.
 */
export function useFirstProblem(form: RefObject<HTMLElement | null>): () => void {
  const [asked, setAsked] = useState(0);
  // In an effect, because the marks are only on the page after the next render.
  useEffect(() => {
    if (!asked) return;
    const problem = form.current?.querySelector<HTMLElement>('[aria-invalid="true"], [data-problem]');
    problem?.scrollIntoView({ block: "center" });
    problem?.focus({ preventScroll: true });
  }, [asked, form]);
  return useCallback(() => setAsked((times) => times + 1), []);
}
