import { Info } from "lucide-react";

import { ApiError, messageOf } from "@/lib/api/errors";

import { FieldError } from "./field";

/** Why a request came to nothing. When it's only the demo that doesn't do it, nothing is wrong, so
 * that isn't in red. */
export function Problem({ error }: { error: unknown }) {
  if (error instanceof ApiError && error.code === "demo") {
    return (
      <p role="status" className="flex items-start gap-1.5 text-xs leading-relaxed text-fg-muted">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        <span>{error.message}</span>
      </p>
    );
  }
  return <FieldError>{messageOf(error)}</FieldError>;
}
