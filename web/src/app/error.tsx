"use client";

import { LogoMark } from "@/components/brand/logo-mark";
import { Glow } from "@/components/ui/glow";
import { PageError } from "@/components/ui/page-error";

/** For pages without the menu, and for when the menu itself breaks. */
export default function RootError({ error }: { error: unknown }) {
  return (
    <main className="relative isolate flex min-h-dvh flex-col items-center justify-center gap-6 px-5 text-center">
      <Glow />
      <LogoMark className="size-10" />
      <PageError error={error} />
    </main>
  );
}
