import { init } from "@sentry/nextjs";

import { SENTRY_OPTIONS } from "@/lib/sentry";

/** For the few things the web app does on its own server. The API has its own (core/report.py). */
export function listen(): void {
  init({ ...SENTRY_OPTIONS, enableOpenTelemetrySetup: false });
}
