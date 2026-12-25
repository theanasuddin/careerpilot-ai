"use client";

import { useSyncExternalStore } from "react";

function subscribe(): () => void {
  return () => {};
}

function isApple(): boolean {
  return /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
}

/** The keys on Windows and Linux, or those on Apple devices. Without any, the ones for the palette. */
export function useShortcutLabel(keys = "Ctrl K", onApple = "⌘K"): string {
  const apple = useSyncExternalStore(subscribe, isApple, () => false);
  return apple ? onApple : keys;
}
