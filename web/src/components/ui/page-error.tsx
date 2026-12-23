"use client";

import { useEffect } from "react";

import { buttonClasses } from "./button-classes";

/** In place of a page that broke, whatever the reason. */
export function PageError({ error }: { error: unknown }) {
  // As if nobody had caught it, so that whoever listens for errors hears about this one too.
  useEffect(() => window.reportError(error), [error]);

  return (
    <div className="space-y-6" role="alert">
      <div className="space-y-2">
        <h1 className="text-2xl font-bold text-fg">Something broke on this page</h1>
        <p className="text-sm text-fg-muted">
          That&apos;s our mistake. Everything you saved is still there, and loading the page again often helps.
        </p>
      </div>
      <button type="button" className={buttonClasses("secondary")} onClick={() => window.location.reload()}>
        Load it again
      </button>
    </div>
  );
}
