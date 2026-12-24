"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { LoaderCircle } from "lucide-react";
import { useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";
import { describedBy, Field, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useSendMessage } from "@/lib/api/messages";
import { useMe } from "@/lib/api/queries";

import { useMessageDialog } from "./message-context";

const SHORTEST = 3;
const LONGEST = 3000;
const HINT = "It goes out by email, with your address, the page you're on and which browser you use.";

/** What's wrong or missing, in someone's own words. What they typed is still there when they
 * close it by mistake. */
export function MessageDialog() {
  const { open, setOpen } = useMessageDialog();
  const id = useId();
  const { data: me } = useMe();
  const send = useSendMessage();
  const [draft, setDraft] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);
  const message = draft.trim();

  function onOpenChange(next: boolean) {
    setOpen(next);
    if (!next) send.reset();
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      {send.isSuccess ? (
        <DialogPanel
          title="Thanks, it's on its way"
          description={`Anas gets it by email${me?.email ? ` and can answer you at ${me.email}` : ""}.`}
          className="top-[20dvh] max-w-md"
        >
          <div className="flex justify-end">
            <Dialog.Close asChild>
              <Button variant="secondary">Close</Button>
            </Dialog.Close>
          </div>
        </DialogPanel>
      ) : (
        <DialogPanel
          title="Send feedback"
          description="Tell Anas, who builds CareerPilot, what's wrong or what you're missing."
          first={box}
        >
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              send.mutate(message, { onSuccess: () => setDraft("") });
            }}
          >
            <Field id={id} label="Your message" hint={HINT}>
              <Textarea
                ref={box}
                id={id}
                rows={5}
                maxLength={LONGEST}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                placeholder="What happened, and what did you expect?"
                {...describedBy(id, { hint: HINT })}
              />
            </Field>
            <Problem error={send.error} />
            <div className="flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button variant="ghost">Cancel</Button>
              </Dialog.Close>
              <Button type="submit" disabled={message.length < SHORTEST || send.isPending}>
                {send.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
                Send
              </Button>
            </div>
          </form>
        </DialogPanel>
      )}
    </Dialog.Root>
  );
}
