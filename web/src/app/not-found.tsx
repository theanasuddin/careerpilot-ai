import { Logo } from "@/components/brand/logo";
import { ButtonLink } from "@/components/ui/button";
import { Glow } from "@/components/ui/glow";

export default function NotFound() {
  return (
    <main className="relative isolate flex min-h-dvh flex-col items-center justify-center gap-6 px-5 text-center">
      <Glow />
      <Logo />
      <div className="space-y-2">
        <h1 className="text-2xl font-bold">We couldn&apos;t find that page</h1>
        <p className="text-sm text-fg-muted">The link may be old, or the page may have moved.</p>
      </div>
      <ButtonLink href="/" variant="secondary">
        Go to the start page
      </ButtonLink>
    </main>
  );
}
