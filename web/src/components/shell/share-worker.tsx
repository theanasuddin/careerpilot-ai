"use client";

import { useEffect } from "react";

/** Puts the worker in place that takes what other apps on a phone share with this one. Only the
 * installed app is in their Share menu. */
export function ShareWorker() {
  useEffect(() => {
    if (!("serviceWorker" in navigator) || !window.matchMedia("(display-mode: standalone)").matches) return;
    // Without it, links and texts still arrive.
    navigator.serviceWorker.register("/share.js", { scope: "/jobs/share" }).catch(() => {});
  }, []);
  return null;
}
