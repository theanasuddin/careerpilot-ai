"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { ImageUp, LoaderCircle, Undo2 } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";
import { FieldError } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useSaveSignature } from "@/lib/api/design";
import { inkOf, type Shape } from "@/lib/ink";
import { signatureOn } from "@/lib/photo";

import { SignaturePad } from "./signature-pad";

/** Where someone draws their signature, or gets it from a picture. */
export function SignatureDialog({
  open,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  useOnLeave(() => onOpenChange(false));
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <DialogPanel
        title="Your signature"
        description="Draw it with a finger, a pen or the mouse. Or sign on white paper and pick a photo of that, and we take the ink out of it."
        className="max-w-xl!"
      >
        <Signing onSaved={onSaved} />
      </DialogPanel>
    </Dialog.Root>
  );
}

function Signing({ onSaved }: { onSaved: () => void }) {
  // What came onto the sheet one after the other: a stroke, or all the ink of a picture.
  const [steps, setSteps] = useState<Shape[][]>([]);
  const [looking, setLooking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const save = useSaveSignature();
  const file = useRef<HTMLInputElement>(null);
  const ink = steps.flat();
  const empty = ink.length === 0;

  async function take(picture: File | undefined) {
    if (!picture) return;
    setProblem(null);
    setLooking(true);
    try {
      const found = await signatureOn(picture);
      if (found) setSteps([found]);
      else setProblem("We can't find a signature in that picture. Try one of nothing but the signature, on white paper and in good light.");
    } catch {
      setProblem("That's not a picture we can open. JPEG and PNG work.");
    }
    setLooking(false);
  }

  return (
    <div className="space-y-3">
      <SignaturePad ink={ink} onStroke={(shape) => setSteps((before) => [...before, [shape]])} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <input
          ref={file}
          type="file"
          accept="image/*"
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(event) => {
            void take(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
        <Button size="sm" variant="ghost" className="-ml-3" disabled={looking} onClick={() => file.current?.click()}>
          {looking ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <ImageUp aria-hidden="true" />}
          {looking ? "Looking for the ink" : "Use a picture"}
        </Button>
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" disabled={empty} onClick={() => setSteps((before) => before.slice(0, -1))}>
            <Undo2 aria-hidden="true" />
            Undo
          </Button>
          <Button size="sm" variant="ghost" disabled={empty} onClick={() => setSteps([])}>
            Start over
          </Button>
        </div>
      </div>
      <FieldError>{problem}</FieldError>
      <Problem error={save.error} />
      <p className="text-xs leading-relaxed text-fg-muted">
        We keep only the ink. A photo of it stays on your device.
        <span className="hidden pointer-fine:inline"> A finger draws better than a mouse, so try this page on your phone.</span>
      </p>
      <div className="flex justify-end gap-2 pt-1">
        <Dialog.Close asChild>
          <Button variant="ghost">Cancel</Button>
        </Dialog.Close>
        <Button disabled={empty || save.isPending} onClick={() => save.mutate(inkOf(ink), { onSuccess: onSaved })}>
          {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Use it
        </Button>
      </div>
    </div>
  );
}
