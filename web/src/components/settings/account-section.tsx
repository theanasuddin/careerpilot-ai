"use client";

import { LogOut } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { leaveDemo, signOut } from "@/lib/auth";

export function AccountSection({ email, inDemo }: { email: string | null | undefined; inDemo: boolean }) {
  const [leaving, setLeaving] = useState(false);

  return (
    <Card id="account" aria-labelledby="account-title" className="scroll-mt-24">
      <CardHeader id="account-title" title="Account" />
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p className="text-sm text-fg-muted">
          {inDemo ? (
            "You're in your own copy of the demo. When you leave, it's deleted."
          ) : (
            <>
              Signed in as <span className="font-medium text-fg">{email ?? "unknown"}</span>
            </>
          )}
        </p>
        <Button
          variant="secondary"
          size="sm"
          disabled={leaving}
          onClick={() => {
            setLeaving(true);
            void (inDemo ? leaveDemo() : signOut());
          }}
        >
          <LogOut aria-hidden="true" />
          {inDemo ? "Leave the demo" : leaving ? "Signing out..." : "Sign out"}
        </Button>
      </div>
    </Card>
  );
}
