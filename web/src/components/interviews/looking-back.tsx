"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { LoaderCircle, Mail } from "lucide-react";
import { useId, useState } from "react";

import { OwnEmail, type Message } from "@/components/applications/own-email";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { DialogPanel } from "@/components/ui/dialog";
import { Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useFollowedUp } from "@/lib/api/applications";
import type { ApplicationDetail, Interview, Preparation } from "@/lib/api/client";
import { useProfile } from "@/lib/api/queries";
import { followUpDay, pastPhrase } from "@/lib/applications";
import { thankYou } from "@/lib/interviews";

import { AddQuestion } from "./add-question";

/** A few words of thanks, which go out from the person's own email. */
function ThankYou({
  application,
  interview,
  onDone,
}: {
  application: ApplicationDetail;
  interview: Interview;
  onDone: () => void;
}) {
  const id = useId();
  const { data: person } = useProfile();
  const [about, setAbout] = useState("");
  // Once they've changed the message by hand, it stays the way they wrote it.
  const [own, setOwn] = useState<Message | null>(null);
  const sent = useFollowedUp();
  const next = application.next ?? { text: "See if they've answered", on: followUpDay(new Date(), 7) };
  return (
    <div className="space-y-4">
      <Field id={id} label="Something you talked about" optional>
        <Input
          id={id}
          value={about}
          disabled={own !== null}
          placeholder="how you plan the routes"
          onChange={(event) => setAbout(event.target.value)}
        />
      </Field>
      <OwnEmail message={own ?? thankYou(application, interview, person, about)} onChange={setOwn} />
      <div className="space-y-3 border-t border-line pt-4">
        <Problem error={sent.error} />
        <Button
          size="sm"
          disabled={sent.isPending}
          onClick={() =>
            sent.mutate({ id: application.id, note: "Thanked them for the interview.", next }, { onSuccess: onDone })
          }
        >
          {sent.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          I&apos;ve sent it
        </Button>
      </div>
    </div>
  );
}

/** Right after an interview: what they asked, a word of thanks, and what comes next. */
export function LookingBack({
  application,
  interview,
  preparation,
}: {
  application: ApplicationDetail;
  interview: Interview;
  preparation: Preparation;
}) {
  const titleId = useId();
  const [thanking, setThanking] = useState(false);
  useOnLeave(() => setThanking(false));
  const asked = preparation.questions.filter((question) => question.asked);
  return (
    <Card aria-labelledby={titleId} className="space-y-5">
      <CardHeader
        id={titleId}
        title="How did it go?"
        description={`${interview.name}, ${pastPhrase(interview.on)}. Write down what they asked while you still know it. It helps with the next round, and with the next employer.`}
        alone
      />
      {asked.length ? (
        <ul className="list-disc space-y-1.5 pl-4 text-sm leading-relaxed text-fg marker:text-fg-muted" aria-label="What they asked">
          {asked.map((question) => (
            <li key={question.id} className="[overflow-wrap:anywhere]">
              {question.question}
            </li>
          ))}
        </ul>
      ) : null}
      <AddQuestion
        applicationId={application.id}
        label="They asked"
        like="One question at a time"
        what={{ asked: true }}
      />
      <div className="flex flex-wrap gap-2 border-t border-line pt-5">
        <Button size="sm" variant="secondary" onClick={() => setThanking(true)}>
          <Mail aria-hidden="true" />
          Write a thank-you
        </Button>
        <ButtonLink size="sm" variant="ghost" href={`/applications/${application.id}#next-step`}>
          Plan what comes next
        </ButtonLink>
      </div>
      <Dialog.Root open={thanking} onOpenChange={setThanking}>
        <DialogPanel
          title="Say thank you"
          description="Nobody has to, and few do. It takes a minute, and it goes out from your own email."
        >
          <ThankYou application={application} interview={interview} onDone={() => setThanking(false)} />
        </DialogPanel>
      </Dialog.Root>
    </Card>
  );
}
