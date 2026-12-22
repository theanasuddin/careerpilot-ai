"use client";

import { useEffect, useState } from "react";

/**
 * Open or closed, for a menu that stays around on every page. The browser's back button closes
 * it, or it would lie on top of the page that comes back.
 */
export function useOpenState(): [boolean, (open: boolean) => void] {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const close = () => setOpen(false);
    window.addEventListener("popstate", close);
    return () => window.removeEventListener("popstate", close);
  }, [open]);

  return [open, setOpen];
}
