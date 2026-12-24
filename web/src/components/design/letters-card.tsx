"use client";

import { PenLine } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import { Switch } from "@/components/ui/switch";
import { UndoNote } from "@/components/ui/undo-note";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { Design, DesignPage, Ink } from "@/lib/api/client";
import { useSaveSignature } from "@/lib/api/design";
import { cn } from "@/lib/cn";
import { pathOf } from "@/lib/ink";

import { SignatureDialog } from "./signature-dialog";
import type { Set } from "./type-cards";

/** What only letters have: someone's name in their own hand. */
export function LettersCard({ page: { signature }, design, set }: { page: DesignPage; design: Design; set: Set }) {
  const [signing, setSigning] = useState(false);
  // The one they've just deleted, as long as they can have it back.
  const [deleted, setDeleted] = useState<Ink | null>(null);
  const save = useSaveSignature();
  const sign = useRef<HTMLButtonElement>(null);
  useOnLeave(() => setDeleted(null));

  function keep(ink: Ink | null) {
    save.mutate(ink, {
      onSuccess: () => {
        setDeleted(ink ? null : signature);
        set("signature", ink !== null);
        // The button that did it is gone.
        sign.current?.focus();
      },
    });
  }

  return (
    <Card aria-labelledby="letters-title">
      <CardHeader id="letters-title" title="Your letters" />
      <div className="space-y-4">
        <Switch
          label="Signature"
          hint={
            signature
              ? "It stands above your name at the end of every letter."
              : "Leaves room above your name, to sign on paper. Or add your signature here, and every letter ends with it."
          }
          checked={design.signature}
          onChange={(event) => set("signature", event.target.checked)}
        />
        <div className="flex flex-col items-start gap-x-4 gap-y-2 sm:flex-row sm:items-center">
          {signature ? (
            <svg
              viewBox={`0 0 ${signature.width} ${signature.height}`}
              role="img"
              aria-label="Your signature"
              className="h-20 w-52 max-w-full rounded-lg bg-white px-4 py-3 text-black ring-1 ring-line"
            >
              <path d={pathOf(signature.shapes)} fill="currentColor" />
            </svg>
          ) : null}
          <div className={cn("flex gap-1", signature && "max-sm:-ml-3")}>
            {/* The same button before and after, so that the focus can go back to it. */}
            <Button
              ref={sign}
              size="sm"
              variant={signature ? "ghost" : "secondary"}
              onClick={() => setSigning(true)}
            >
              {signature ? null : <PenLine aria-hidden="true" />}
              {signature ? "Change it" : "Add your signature"}
            </Button>
            {signature ? (
              <Button size="sm" variant="ghost" disabled={save.isPending} onClick={() => keep(null)}>
                Delete it
              </Button>
            ) : null}
          </div>
        </div>
        <Problem error={save.error} />
      </div>
      <SignatureDialog
        open={signing}
        onOpenChange={setSigning}
        onSaved={() => {
          setSigning(false);
          setDeleted(null);
          set("signature", true);
        }}
      />
      {deleted && !signature ? (
        <UndoNote onUndo={() => keep(deleted)} onClose={() => setDeleted(null)}>
          Your signature is deleted.
        </UndoNote>
      ) : null}
    </Card>
  );
}
