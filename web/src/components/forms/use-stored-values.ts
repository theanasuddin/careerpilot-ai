"use client";

import { useEffect, useRef } from "react";
import type { FieldValues, UseFormReset } from "react-hook-form";

/**
 * Brings an open form up to date when what's stored changes somewhere else, such as on another
 * device. Fields with unsaved typing keep it.
 *
 * `stored` has to be the same object until the data changes.
 */
export function useStoredValues<T extends FieldValues>(reset: UseFormReset<T>, stored: T): void {
  const shown = useRef(stored);
  useEffect(() => {
    if (shown.current === stored) return;
    shown.current = stored;
    reset(stored, { keepDirtyValues: true });
  }, [reset, stored]);
}
