import { captureException, init } from "@sentry/nextjs";

import { SENTRY_OPTIONS } from "@/lib/sentry";

/** Starts to listen, and hands in the errors from before. */
export function listen(missed: unknown[]): void {
  init(SENTRY_OPTIONS);
  missed.forEach((error) => captureException(error));
}
