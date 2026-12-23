"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { LoaderCircle, Mail } from "lucide-react";
import { useId, useState } from "react";

import { CopyButton } from "@/components/letters/exports";
import { Button } from "@/components/ui/button";
import { buttonClasses } from "@/components/ui/button-classes";
import { DialogPanel } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useChangeApplication, useFollowedUp } from "@/lib/api/applications";
import type { Application, FullProfile } from "@/lib/api/client";
import { useProfile } from "@/lib/api/queries";
import { dayLabel, followUpDay, followUpMessage } from "@/lib/applications";

/** A button that opens a message to an employer who hasn't answered. */
export function FollowUp({ application }: { application: Application }) {
  const [open, setOpen] = useState(false);
  const profile = useProfile();
  useOnLeave(() => setOpen(false));
  return (
    <>
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
        Write a follow-up
      </Button>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <DialogPanel
          title="Ask how it's going"
          description="Change it as you like, and send it from your own email. If the ad names someone, write to them."
        >
          <Message application={application} person={profile.data} onDone={() => setOpen(false)} />
        </DialogPanel>
      </Dialog.Root>
    </>
  );
}

function Message({
  application,
  person,
  onDone,
}: {
  application: Application;
  person: FullProfile | undefined;
  onDone: () => void;
}) {
  const id = useId();
  const [{ subject, body }, setMessage] = useState(() => followUpMessage(application, person));
  const sent = useFollowedUp();
  const close = useChangeApplication();
  const pending = sent.isPending || close.isPending;
  const lookAgain = followUpDay(new Date(), 7);

  return (
    <div className="space-y-4">
      <Field id={`${id}-subject`} label="Subject">
        <Input
          id={`${id}-subject`}
          value={subject}
          onChange={(event) => setMessage({ subject: event.target.value, body })}
        />
      </Field>
      <Field id={`${id}-body`} label="Message">
        <Textarea
          id={`${id}-body`}
          rows={9}
          className="field-sizing-content"
          value={body}
          onChange={(event) => setMessage({ subject, body: event.target.value })}
        />
      </Field>
      <div className="flex flex-wrap gap-2">
        <a
          href={`mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body.replaceAll("\n", "\r\n"))}`}
          className={buttonClasses("secondary", "sm")}
        >
          <Mail aria-hidden="true" />
          Open in my email
        </a>
        <CopyButton text={body} label="Copy the message" />
      </div>
      <div className="space-y-3 border-t border-line pt-4">
        <p className="text-sm text-fg-muted">
          Once it&apos;s sent, we&apos;ll note it down and remind you on {dayLabel(lookAgain)} to look for an answer.
        </p>
        <Problem error={sent.error ?? close.error} />
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            disabled={pending}
            onClick={() =>
              sent.mutate(
                {
                  id: application.id,
                  note: "Asked them how it's going.",
                  next: { text: "See if they've answered", on: lookAgain },
                },
                { onSuccess: onDone },
              )
            }
          >
            {sent.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            I&apos;ve sent it
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={pending}
            onClick={() =>
              close.mutate({ id: application.id, stage: "closed", outcome: "no_answer" }, { onSuccess: onDone })
            }
          >
            Close it as unanswered
          </Button>
        </div>
      </div>
    </div>
  );
}
