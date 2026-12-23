import type { Instrumentation } from "next";

export async function register() {
  if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
    const { listen } = await import("@/lib/sentry-server");
    listen();
  }
}

export const onRequestError: Instrumentation.onRequestError = async (error, request, context) => {
  if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
    const { captureRequestError } = await import("@sentry/nextjs");
    captureRequestError(error, request, context);
  }
};
