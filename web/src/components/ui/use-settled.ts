"use client";

import { useEffect, useState } from "react";

/** A value once it has stopped changing for a moment, for when every change costs something. */
export function useSettled<T>(value: T, waitMs = 250): T {
  const [settled, setSettled] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), waitMs);
    return () => clearTimeout(timer);
  }, [value, waitMs]);

  return settled;
}
