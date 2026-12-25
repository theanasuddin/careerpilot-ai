import { Children, type ReactNode } from "react";

import { cn } from "@/lib/cn";

/**
 * Facts side by side, with a dot between them. One that doesn't fit begins the next line. Its dot
 * then falls off the edge, so there's never one at the end of a line or at its start.
 */
export function Dotted({ className, children }: { className?: string; children: ReactNode }) {
  const facts = Children.toArray(children).filter((fact) => fact !== "");
  return (
    // A little wider than what's in it, or the edge would cut off the outline of a link.
    <p className={cn("-mx-1 overflow-x-clip px-1 [overflow-wrap:anywhere]", className)}>
      <span className="-ml-3 flex flex-wrap">
        {facts.map((fact, index) => (
          <span key={index} className="relative min-w-0 pl-3">
            {index ? <span aria-hidden="true" className="absolute left-1">·</span> : null}
            {fact}
          </span>
        ))}
      </span>
    </p>
  );
}
