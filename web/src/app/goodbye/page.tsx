import type { Metadata } from "next";
import Link from "next/link";

import { Logo } from "@/components/brand/logo";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { Glow } from "@/components/ui/glow";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { AUTHOR } from "@/lib/site";

export const metadata: Metadata = { title: "Account deleted" };

/** Where someone lands who has just deleted their account. */
export default function GoodbyePage() {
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
          <div className="space-y-4 rounded-xl bg-surface/60 p-6 text-sm leading-relaxed text-fg-muted shadow-sm ring-1 ring-line md:p-8">
            <h1 className="text-2xl font-bold tracking-tight text-fg">Your account is deleted</h1>
            <p>
              Your profile, CVs, applications, letters and chats are gone, and so is your sign-in.
              We hope you got the job.
            </p>
            <p>
              If you&apos;d like to come back one day, ask{" "}
              <a
                href={AUTHOR.url}
                className="text-fg underline decoration-dotted underline-offset-4 hover:text-accent-text"
              >
                {AUTHOR.name}
              </a>{" "}
              for a new invite.
            </p>
          </div>
        </div>
        <p className="mt-10 text-center text-sm text-fg-muted">
          <Link href="/" className="underline decoration-dotted underline-offset-4 hover:text-fg">
            To the first page
          </Link>
        </p>
      </div>
    </main>
  );
}
