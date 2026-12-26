"use client";

import { X } from "lucide-react";
import type { ReactNode } from "react";

/** At the bottom of the screen: what just happened, and one thing to do about it. */
export function BottomNote({
  children,
  action,
  onAction,
  onClose,
}: {
  children: ReactNode;
  action: string;
  onAction: () => void;
  onClose: () => void;
}) {
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-6 z-40 flex justify-center px-5 lg:left-64">
      <div className="pointer-events-auto flex max-w-lg animate-pop items-center gap-4 rounded-lg bg-fill py-2 pl-4 pr-2 text-sm shadow-2xl ring-1 ring-line">
        <p role="status" className="min-w-0 text-fg-muted">
          {children}
        </p>
        <button
          type="button"
          onClick={onAction}
          className="shrink-0 font-medium text-accent-text underline-offset-4 hover:underline"
        >
          {action}
        </button>
        <button
          type="button"
          onClick={onClose}
          className="grid size-7 shrink-0 place-items-center rounded-md text-fg-muted hover:bg-surface hover:text-fg"
        >
          <X className="size-4" aria-hidden="true" />
          <span className="sr-only">Close</span>
        </button>
      </div>
    </div>
  );
}

/** What just happened, and a way to take it back. */
export function UndoNote({ onUndo, ...note }: { children: ReactNode; onUndo: () => void; onClose: () => void }) {
  return <BottomNote action="Undo" onAction={onUndo} {...note} />;
}
