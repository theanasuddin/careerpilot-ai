import Link from "next/link";
import type { ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { Glow } from "@/components/ui/glow";
import { HairlineFrame } from "@/components/ui/hairline-frame";

export default function SignInLayout({ children }: { children: ReactNode }) {
  return (
    <main className="relative isolate flex min-h-dvh flex-col items-center justify-center overflow-x-clip px-5 py-16">
      <Glow />
      <div className="absolute right-5 top-5">
        <ThemeMenu align="end" />
      </div>
      <div className="w-full max-w-sm">
        <Logo className="mb-10" />
        <div className="relative">
          <HairlineFrame />
          <div className="rounded-xl bg-surface/60 p-6 shadow-sm ring-1 ring-line md:p-8">{children}</div>
        </div>
        <p className="mt-10 text-center text-sm text-fg-muted">
          <Link href="/" className="underline decoration-dotted underline-offset-4 hover:text-fg">
            What is CareerPilot?
          </Link>
          <span className="mx-3" aria-hidden="true">
            ·
          </span>
          <Link href="/privacy" className="underline decoration-dotted underline-offset-4 hover:text-fg">
            Privacy
          </Link>
        </p>
      </div>
    </main>
  );
}
