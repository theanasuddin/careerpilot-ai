import type { Metadata } from "next";
import { Suspense } from "react";

import { Logo } from "@/components/brand/logo";
import { StopEmails } from "@/components/emails/stop-emails";
import { QueryProvider } from "@/components/shell/query-provider";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { Glow } from "@/components/ui/glow";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Your emails" };

/** Behind the link at the bottom of our emails. People can read them where they aren't signed
 * in, so this page works without it. */
export default function StopEmailsPage() {
  return (
    <main className="relative isolate flex min-h-dvh flex-col items-center justify-center overflow-x-clip px-5 py-16">
      <Glow />
      <div className="absolute right-5 top-5">
        <ThemeMenu align="end" />
      </div>
      <div className="w-full max-w-md">
        <Logo className="mb-10" />
        <div className="relative">
          <HairlineFrame />
          <div className="rounded-xl bg-surface/60 p-6 shadow-sm ring-1 ring-line md:p-8">
            <h1 className="text-2xl font-bold tracking-tight">Your emails</h1>
            <QueryProvider>
              <Suspense fallback={<Skeleton className="mt-6 h-52 rounded-lg" />}>
                <StopEmails />
              </Suspense>
            </QueryProvider>
          </div>
        </div>
      </div>
    </main>
  );
}
