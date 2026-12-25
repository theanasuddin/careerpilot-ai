"use client";

import { Mail } from "lucide-react";
import { useId } from "react";

import { buttonClasses } from "@/components/ui/button-classes";
import { CopyButton } from "@/components/ui/copy-button";
import { Field, Input, Textarea } from "@/components/ui/field";

export type Message = { subject: string; body: string };

/** An email to change and to send from one's own address. We never send it. */
export function OwnEmail({ message, onChange }: { message: Message; onChange: (message: Message) => void }) {
  const id = useId();
  const { subject, body } = message;
  const inMail = encodeURIComponent(body.replaceAll("\n", "\r\n"));
  return (
    <>
      <Field id={`${id}-subject`} label="Subject">
        <Input
          id={`${id}-subject`}
          value={subject}
          onChange={(event) => onChange({ subject: event.target.value, body })}
        />
      </Field>
      <Field id={`${id}-body`} label="Message">
        <Textarea
          id={`${id}-body`}
          rows={9}
          className="field-sizing-content"
          value={body}
          onChange={(event) => onChange({ subject, body: event.target.value })}
        />
      </Field>
      <div className="flex flex-wrap gap-2">
        <a href={`mailto:?subject=${encodeURIComponent(subject)}&body=${inMail}`} className={buttonClasses("secondary", "sm")}>
          <Mail aria-hidden="true" />
          Open in my email
        </a>
        <CopyButton text={body} label="Copy the message" />
      </div>
    </>
  );
}
