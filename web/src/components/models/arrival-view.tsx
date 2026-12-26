"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

import { ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import { PulseDot } from "@/components/ui/pulse-dot";
import { useConnectAccount, useModelChoices, usePickModel } from "@/lib/api/models";
import { MODELS_PATH, takeAnswer } from "@/lib/models";

import { ConnectButton } from "./connect-button";

/** What OpenRouter sent back with them wasn't a yes to anything that this browser asked. */
class NoAnswer extends Error {}

/** Where people come back to from OpenRouter. It's done in a second, and then they're where they
 * were before. */
export function ArrivalView() {
  const router = useRouter();
  const connect = useConnectAccount();
  const pick = usePickModel();
  const { data: choices } = useModelChoices();
  const begun = useRef(false);

  const { mutate: arrive, error } = useMutation({
    mutationFn: async () => {
      const answer = takeAnswer(new URLSearchParams(window.location.search));
      // It worked once and won't again, so it doesn't have to stay in the address.
      window.history.replaceState(null, "", window.location.pathname);
      if (answer.code === null) throw new NoAnswer();
      await connect.mutateAsync({ code: answer.code, verifier: answer.verifier });
      if (answer.wanted) {
        const { kinds, name } = answer.wanted;
        // They can still pick it by hand, and the account is what they came for.
        await pick.mutateAsync({ kinds, name, own: true }).catch(() => undefined);
      }
      return answer.back;
    },
    onSuccess: (back) => router.replace(back),
  });

  useEffect(() => {
    if (begun.current) return;
    begun.current = true;
    arrive();
  }, [arrive]);

  if (!error) {
    return (
      <Card className="max-w-xl">
        <h1 className="text-lg font-semibold text-fg">Connecting your account</h1>
        <p role="status" className="mt-2 flex items-start gap-2 text-sm text-fg-muted">
          <PulseDot className="relative mt-1.5 size-2" />
          Fetching our key from OpenRouter. It takes a second.
        </p>
      </Card>
    );
  }
  return (
    <Card className="max-w-xl space-y-5">
      <div className="space-y-2">
        <h1 className="text-lg font-semibold text-fg">Your account isn&apos;t connected</h1>
        <p className="text-sm leading-relaxed text-fg-muted">
          {error instanceof NoAnswer
            ? "Either you said no at OpenRouter, or more than 15 minutes went by. Nothing has changed."
            : "OpenRouter said yes, but the last step didn't work. Nothing has changed."}
        </p>
      </div>
      {error instanceof NoAnswer ? null : <Problem error={error} />}
      <div className="flex flex-wrap items-start gap-2">
        {choices?.connect_at ? <ConnectButton connectAt={choices.connect_at}>Try again</ConnectButton> : null}
        <ButtonLink variant="ghost" href={MODELS_PATH}>
          Back to the settings
        </ButtonLink>
      </div>
    </Card>
  );
}
