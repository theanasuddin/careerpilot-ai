"use client";

import { useState } from "react";

import { leaveDemo } from "@/lib/auth";

/** Says where someone is for as long as they're in the demo. It's on every page and hidden on
 * those of an account, so nothing moves when the scripts have loaded. */
export function DemoBar() {
  const [leaving, setLeaving] = useState(false);
  return (
    <aside
      aria-label="About the demo"
      className="hidden flex-wrap items-baseline justify-between gap-x-8 gap-y-1 border-b border-line bg-surface px-5 py-3 text-sm demo:flex md:px-10"
    >
      <p className="text-fg-muted">
        <span className="font-medium text-fg">This is Mira&apos;s job search, and Mira is made up.</span>{" "}
        {/* A phone has no room for it on every page, and the door to the demo says it too. */}
        <span className="max-sm:hidden">
          Change what you like. It&apos;s your own copy, and it&apos;s gone after a day.
        </span>
      </p>
      <button
        type="button"
        disabled={leaving}
        onClick={() => {
          setLeaving(true);
          void leaveDemo();
        }}
        className="font-medium text-accent-text underline-offset-4 hover:underline disabled:opacity-50"
      >
        Leave the demo
      </button>
    </aside>
  );
}
