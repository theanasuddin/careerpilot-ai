"use client";

import { LogOut } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { signOut } from "@/lib/auth";

export function AccountSection({ email }: { email: string | null | undefined }) {
  const [signingOut, setSigningOut] = useState(false);

  return (
    <Card id="account" aria-labelledby="account-title" className="scroll-mt-24">
      <CardHeader id="account-title" title="Account" />
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p className="text-sm text-fg-muted">
          Signed in as <span className="font-medium text-fg">{email ?? "unknown"}</span>
        </p>
        <Button
          variant="secondary"
          size="sm"
          disabled={signingOut}
          onClick={() => {
            setSigningOut(true);
            void signOut();
          }}
        >
          <LogOut aria-hidden="true" />
          {signingOut ? "Signing out..." : "Sign out"}
        </Button>
      </div>
    </Card>
  );
}
