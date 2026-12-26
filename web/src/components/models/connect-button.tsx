"use client";

import { useMutation } from "@tanstack/react-query";
import { Plug } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { askingAddress, MODELS_PATH, type Wanted } from "@/lib/models";

/** Where they are, to bring them back to. The settings are long, so there it's the right section. */
function here(): string {
  const { pathname, search, hash } = window.location;
  return pathname.startsWith("/settings") ? MODELS_PATH : `${pathname}${search}${hash}`;
}

/** Leaves for OpenRouter's page, where they say yes or no. */
export function ConnectButton({
  connectAt,
  wanted,
  variant,
  children = "Connect OpenRouter",
}: {
  /** The address of that page. */
  connectAt: string;
  /** What to pick for them when they're back. */
  wanted?: Wanted;
  variant?: "primary" | "secondary";
  children?: string;
}) {
  const leave = useMutation({
    mutationFn: async () => window.location.assign(await askingAddress(connectAt, here(), wanted)),
  });
  return (
    <div className="space-y-2">
      <Button variant={variant} disabled={leave.isPending} onClick={() => leave.mutate()}>
        <Plug aria-hidden="true" />
        {children}
      </Button>
      <Problem error={leave.error} />
    </div>
  );
}
