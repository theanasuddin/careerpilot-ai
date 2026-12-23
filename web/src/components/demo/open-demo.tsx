"use client";

import { LoaderCircle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { call } from "@/lib/api/errors";
import { demoToken, startDemo } from "@/lib/demo";
import { HOME_PATH } from "@/lib/redirect";

/**
 * Makes a copy of the demo and opens it. Only a click does that, because link previews and
 * crawlers follow links too, and each copy takes up room.
 */
export function OpenDemo({ children }: { children: ReactNode }) {
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<unknown>(null);

  // Someone who comes back with the browser's button finds the page as they left it.
  useEffect(() => {
    const reset = (event: PageTransitionEvent) => {
      if (event.persisted) setOpening(false);
    };
    window.addEventListener("pageshow", reset);
    return () => window.removeEventListener("pageshow", reset);
  }, []);

  async function open() {
    setOpening(true);
    setError(null);
    try {
      // They may have a copy already, with things they've changed.
      if (!demoToken()) {
        // Most who read the first page never get here, so it doesn't carry this along.
        const { getApi } = await import("@/lib/api/client");
        startDemo((await call(getApi().POST("/demo"))).token);
      }
    } catch (reason) {
      setError(reason);
      setOpening(false);
      return;
    }
    // A full load, because the API client keeps to who the page was loaded for.
    window.location.assign(HOME_PATH);
  }

  return (
    <div className="space-y-2">
      <Button onClick={() => void open()} disabled={opening}>
        {opening ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        {opening ? "Getting your copy ready" : children}
      </Button>
      <Problem error={error} />
    </div>
  );
}
