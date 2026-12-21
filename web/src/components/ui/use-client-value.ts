"use client";

import { useSyncExternalStore } from "react";

function subscribe(): () => void {
  return () => {};
}

/**
 * A value that only exists in the browser, such as today's date in the visitor's time
 * zone. Renders `fallback` on the server and during hydration, then the real value.
 */
export function useClientValue<T>(read: () => T, fallback: T): T {
  return useSyncExternalStore(subscribe, read, () => fallback);
}
