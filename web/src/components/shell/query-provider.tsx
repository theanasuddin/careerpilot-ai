"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { ApiError } from "@/lib/api/errors";
import { sayGoodbye } from "@/lib/auth";
import { demoToken, endDemo } from "@/lib/demo";

function sendToSignIn(error: unknown) {
  if (error instanceof ApiError && error.status === 401) {
    if (demoToken()) {
      endDemo();
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears the copy's data
      window.location.assign("/demo?over=1");
      return;
    }
    if (error.code === "account_deleted") {
      // In another window or on another device. The sign-in page would send them back here for
      // as long as their old token is good.
      void sayGoodbye();
      return;
    }
    const next = `${window.location.pathname}${window.location.search}`;
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears data cached for the old session
    window.location.assign(`/sign-in?next=${encodeURIComponent(next)}&reason=expired`);
  }
}

function shouldRetry(failureCount: number, error: unknown): boolean {
  // Retrying won't fix a request the API rejected. Network blips and 5xx get two more tries.
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failureCount < 2;
}

export function QueryProvider({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError: sendToSignIn }),
        mutationCache: new MutationCache({ onError: sendToSignIn }),
        defaultOptions: {
          queries: { staleTime: 30_000, retry: shouldRetry, refetchOnWindowFocus: false },
          mutations: { retry: false },
        },
      }),
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
