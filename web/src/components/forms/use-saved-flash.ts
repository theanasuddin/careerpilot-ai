"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** A "Saved" flag that switches itself off after a few seconds. */
export function useSavedFlash(durationMs = 4000): [boolean, () => void] {
  const [saved, setSaved] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  const flash = useCallback(() => {
    window.clearTimeout(timer.current);
    setSaved(true);
    timer.current = window.setTimeout(() => setSaved(false), durationMs);
  }, [durationMs]);

  useEffect(
    () => () => {
      window.clearTimeout(timer.current);
      setSaved(false);
    },
    [],
  );

  return [saved, flash];
}
