"use client";

import { LoaderCircle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

type EnterFormProps = { tokenHash: string; type: string; next: string; children: ReactNode };

/** A plain form, so it also works before our scripts have loaded. */
export function EnterForm({ tokenHash, type, next, children }: EnterFormProps) {
  // A second press would find the link used up by the first.
  const [going, setGoing] = useState(false);

  // Someone who comes back with the browser's button finds the page as they left it.
  useEffect(() => {
    const reset = (event: PageTransitionEvent) => {
      if (event.persisted) setGoing(false);
    };
    window.addEventListener("pageshow", reset);
    return () => window.removeEventListener("pageshow", reset);
  }, []);

  return (
    <form action="/auth/confirm" method="post" className="mt-6" onSubmit={() => setGoing(true)}>
      <input type="hidden" name="token_hash" value={tokenHash} />
      <input type="hidden" name="type" value={type} />
      <input type="hidden" name="next" value={next} />
      <Button type="submit" className="w-full" disabled={going}>
        {going ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        {going ? "Signing you in" : children}
      </Button>
    </form>
  );
}
