"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useMutation } from "@tanstack/react-query";
import { Download, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { DialogPanel } from "@/components/ui/dialog";
import { Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { getApi } from "@/lib/api/client";
import { call } from "@/lib/api/errors";
import { isoDay } from "@/lib/applications";
import { deleteAccount } from "@/lib/auth";
import { saveFile } from "@/lib/save-file";

const WORD = "delete";

async function download(): Promise<void> {
  const everything = await call(getApi().GET("/me/export"));
  const file = new Blob([JSON.stringify(everything, null, 2)], { type: "application/json" });
  saveFile(file, `careerpilot-${isoDay(new Date())}.json`);
}

/** Asks for a word, because nothing brings an account back. */
function DeleteAccount() {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  // It goes on while the next page loads, so the button can't be pressed again.
  const [gone, setGone] = useState(false);
  const remove = useMutation({ mutationFn: deleteAccount, onSuccess: () => setGone(true) });
  const busy = remove.isPending || gone;
  const sure = typed.trim().toLowerCase() === WORD;

  function change(next: boolean) {
    if (busy) return;
    setOpen(next);
    setTyped("");
    remove.reset();
  }
  useOnLeave(() => change(false));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (sure && !busy) remove.mutate();
  }

  return (
    <Dialog.Root open={open} onOpenChange={change}>
      <Dialog.Trigger asChild>
        <Button variant="secondary" size="sm">
          Delete account
        </Button>
      </Dialog.Trigger>
      <DialogPanel
        title="Delete your account?"
        description="Your profile, CVs, applications, letters and chats go right away, together with the jobs you added and your sign-in. We keep no backup, so nobody can bring them back."
        className="top-[16dvh] max-w-md"
      >
        <form onSubmit={submit} className="space-y-5">
          <Field id={id} label={`Type "${WORD}" if you're sure`}>
            <Input
              id={id}
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              disabled={busy}
            />
          </Field>
          <Problem error={remove.error} />
          <div className="flex justify-end gap-2">
            <Dialog.Close asChild>
              <Button variant="ghost" disabled={busy}>
                Keep it
              </Button>
            </Dialog.Close>
            <Button type="submit" disabled={!sure || busy}>
              {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
              {busy ? "Deleting everything" : "Delete everything"}
            </Button>
          </div>
        </form>
      </DialogPanel>
    </Dialog.Root>
  );
}

/** Take everything along, or have it deleted. */
export function DataSection({ inDemo }: { inDemo: boolean }) {
  const copy = useMutation({ mutationFn: download });

  return (
    <Card id="data" aria-labelledby="data-title" className="scroll-mt-24">
      <CardHeader
        id="data-title"
        title="Your data"
        description={
          <>
            What we keep, and who gets to see it, is on the{" "}
            <Link href="/privacy" className="text-fg underline decoration-field underline-offset-4 hover:text-accent-text">
              privacy page
            </Link>
            .
          </>
        }
      />
      <div className="divide-y divide-line">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 pb-5 last:pb-0">
          <div className="min-w-0 max-w-prose space-y-1 text-sm">
            <h3 className="font-medium text-fg">Download everything</h3>
            <p className="leading-relaxed text-fg-muted">
              Your profile, applications, letters, chats and scores in one file that other programs
              can read (JSON). {inDemo ? null : "The CV files themselves are under Documents."}
            </p>
            <Problem error={copy.error} />
          </div>
          <Button variant="secondary" size="sm" disabled={copy.isPending} onClick={() => copy.mutate()}>
            {copy.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              <Download aria-hidden="true" />
            )}
            {copy.isPending ? "Getting it ready" : "Download"}
          </Button>
        </div>
        {inDemo ? null : (
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 pt-5">
            <div className="min-w-0 max-w-prose space-y-1 text-sm">
              <h3 className="font-medium text-fg">Delete your account</h3>
              <p className="leading-relaxed text-fg-muted">
                Everything goes at once, and it can&apos;t be undone.
              </p>
            </div>
            <DeleteAccount />
          </div>
        )}
      </div>
    </Card>
  );
}
