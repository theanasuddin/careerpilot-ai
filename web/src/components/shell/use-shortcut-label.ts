"use client";

import { useSyncExternalStore } from "react";

function subscribe(): () => void {
  return () => {};
}

function isApple(): boolean {
  return /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
}

/** "Ctrl K" on Windows and Linux, "⌘K" on Apple devices. */
export function useShortcutLabel(): string {
  const apple = useSyncExternalStore(subscribe, isApple, () => false);
  return apple ? "⌘K" : "Ctrl K";
}
