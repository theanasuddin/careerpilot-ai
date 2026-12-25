"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import * as Dialog from "@radix-ui/react-dialog";
import { LoaderCircle, ScanText } from "lucide-react";
import { useId, useRef, useState, type ClipboardEvent, type ReactNode, type Ref } from "react";
import { useForm, useWatch } from "react-hook-form";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { DialogPanel } from "@/components/ui/dialog";
import { describedBy, Field, FieldError, Input, Select, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useReadInvitation, useSaveInterview } from "@/lib/api/interviews";
import type { Interview, Moment } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import {
  detailsOf,
  detailsSchema,
  invitationIn,
  isDue,
  KIND_LABELS,
  KINDS,
  lengthLabel,
  LENGTHS,
  NAMES,
  toInterviewInput,
  whenLabel,
  whenOf,
  withInvitation,
  type Details,
} from "@/lib/interviews";

const FIELDS = ["name", "kind", "on", "at", "minutes", "place", "people", "notes"] as const;

const WHERE: Record<Details["kind"], { label: string; like?: string }> = {
  "": { label: "Where", like: "A link, an address or a number" },
  video: { label: "Link to the call", like: "https://" },
  phone: { label: "Number", like: "Who calls whom, and on which number" },
  on_site: { label: "Address", like: "Street, city and floor" },
  recorded: { label: "Link", like: "https://" },
  task: { label: "Link", like: "https://" },
};

/** Something to press instead of typing it. */
function Suggestion({ on, onPress, children }: { on?: boolean; onPress: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onPress}
      className={cn(
        "rounded-full px-3 py-1 text-xs ring-1 ring-inset transition-colors",
        on ? "bg-hue/10 text-fg ring-hue/60" : "bg-surface text-fg-muted ring-line hover:text-fg hover:ring-field",
      )}
    >
      {children}
    </button>
  );
}

/** The email or the message. What's pasted is read right away. */
function InvitationBox({
  ref,
  onRead,
}: {
  ref: Ref<HTMLTextAreaElement>;
  onRead: (moments: Moment[], fill: (details: Details) => Details) => void;
}) {
  const id = useId();
  const [words, setWords] = useState("");
  const read = useReadInvitation();

  function look(said: string) {
    if (!said.trim() || read.isPending) return;
    // The API takes no more, and no invitation is that long.
    read.mutate(said.slice(0, 20_000), {
      onSuccess: (invitation) => onRead(invitation.moments, (details) => withInvitation(details, invitation)),
    });
  }

  function onPaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    const { selectionStart, selectionEnd, value } = event.currentTarget;
    const said = invitationIn(event.clipboardData);
    if (selectionStart !== 0 || selectionEnd !== value.length || !said.trim()) return;
    event.preventDefault();
    setWords(said);
    look(said);
  }

  const found = read.data;
  const nothing = found && !found.moments.length && !found.place && !found.people.length;
  return (
    <div className="space-y-3 rounded-lg border border-dashed border-field p-4">
      <Field id={id} label="The invitation" optional>
        <Textarea
          ref={ref}
          id={id}
          rows={3}
          className="max-h-40 min-h-20!"
          placeholder="Paste the email or the message, and the rest fills itself in."
          value={words}
          onChange={(event) => setWords(event.target.value)}
          onPaste={onPaste}
        />
      </Field>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button size="sm" variant="secondary" disabled={!words.trim() || read.isPending} onClick={() => look(words)}>
          {read.isPending ? (
            <LoaderCircle className="animate-spin" aria-hidden="true" />
          ) : (
            <ScanText aria-hidden="true" />
          )}
          Read it
        </Button>
        <p role="status" className="min-w-0 flex-1 basis-48 text-xs leading-relaxed text-fg-muted">
          {!found || read.isPending
            ? "Simple rules read it, not a model, and it isn't kept."
            : nothing
              ? "We found no day, place or person in it. Fill in what you know."
              : "Filled in below. Look it over before you save it."}
        </p>
      </div>
      {found && !read.isPending ? found.remarks.map((remark) => <CheckNote key={remark}>{remark}</CheckNote>) : null}
      <Problem error={read.error} />
    </div>
  );
}

function InterviewForm({
  box,
  applicationId,
  interview,
  onDone,
}: {
  box: Ref<HTMLTextAreaElement>;
  applicationId: string;
  interview: Interview | null;
  onDone: () => void;
}) {
  const id = useId();
  const save = useSaveInterview(applicationId, interview?.id ?? null);
  const [formError, setFormError] = useState<string | null>(null);
  const [offered, setOffered] = useState<Moment[]>([]);
  const {
    register,
    control,
    handleSubmit,
    setError,
    setValue,
    getValues,
    reset,
    formState: { errors },
  } = useForm<Details>({ resolver: zodResolver(detailsSchema), defaultValues: detailsOf(interview) });
  const [name, kind, on, at, minutes] = useWatch({ control, name: ["name", "kind", "on", "at", "minutes"] });
  const due = isDue({ kind: kind || null });
  const lengths = [...new Set([...LENGTHS, ...(minutes ? [Number(minutes)] : [])])].toSorted((a, b) => a - b);

  async function submit(details: Details) {
    setFormError(null);
    try {
      await save.mutateAsync(toInterviewInput(details));
      onDone();
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
    }
  }

  /** What goes on a field and on what's around it. */
  function field(name: (typeof FIELDS)[number], hint?: ReactNode) {
    const error = errors[name]?.message;
    const fieldId = `${id}-${name}`;
    return {
      around: { id: fieldId, hint, error },
      control: { id: fieldId, ...register(name), ...describedBy(fieldId, { hint, error }) },
    };
  }

  const fields = {
    name: field("name"),
    kind: field("kind"),
    on: field("on"),
    at: field("at"),
    minutes: field("minutes"),
    place: field("place"),
    people: field("people", "One on each line. No model gets their names."),
    notes: field("notes"),
  };

  return (
    <form onSubmit={handleSubmit(submit)} className="@container space-y-6" noValidate>
      {interview ? null : (
        <InvitationBox
          ref={box}
          onRead={(moments, fill) => {
            reset(fill(getValues()));
            setOffered(moments.length > 1 ? moments : []);
            setFormError(null);
          }}
        />
      )}
      {offered.length ? (
        <div role="group" aria-labelledby={`${id}-offered`} className="space-y-2">
          <p id={`${id}-offered`} className="text-sm font-medium text-fg">
            They offer more than one time. Which one is yours?
          </p>
          <div className="flex flex-wrap gap-2">
            {offered.map((moment) => (
              <Suggestion
                key={`${moment.on} ${moment.at}`}
                on={moment.on === on && (moment.at ?? "") === at}
                onPress={() => {
                  const { on, at, minutes } = whenOf(moment);
                  setValue("on", on);
                  setValue("at", at);
                  setValue("minutes", minutes);
                }}
              >
                {whenLabel({ ...moment, kind: kind || null })}
              </Suggestion>
            ))}
          </div>
        </div>
      ) : null}
      <div className="grid grid-cols-1 gap-x-4 gap-y-5 @md:grid-cols-6">
        <div className="space-y-2 @md:col-span-4">
          <Field label="What" {...fields.name.around}>
            <Input autoComplete="off" placeholder="First call" {...fields.name.control} />
          </Field>
          {name ? null : (
            <div className="flex flex-wrap gap-1.5">
              {NAMES.map((each) => (
                <Suggestion key={each} onPress={() => setValue("name", each, { shouldValidate: true })}>
                  {each}
                </Suggestion>
              ))}
            </div>
          )}
        </div>
        <Field label="How" optional className="@md:col-span-2" {...fields.kind.around}>
          <Select {...fields.kind.control}>
            <option value="">Not said</option>
            {KINDS.map((each) => (
              <option key={each} value={each}>
                {KIND_LABELS[each]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={due ? "To be done by" : "Day"} className="@md:col-span-2" {...fields.on.around}>
          <Input type="date" {...fields.on.control} />
        </Field>
        <Field label="Time" optional className="@md:col-span-2" {...fields.at.around}>
          <Input type="time" {...fields.at.control} />
        </Field>
        {due ? null : (
          <Field label="Length" optional className="@md:col-span-2" {...fields.minutes.around}>
            <Select {...fields.minutes.control}>
              <option value="">Not said</option>
              {lengths.map((each) => (
                <option key={each} value={each}>
                  {lengthLabel(each)}
                </option>
              ))}
            </Select>
          </Field>
        )}
        <Field label={WHERE[kind].label} optional className="@md:col-span-6" {...fields.place.around}>
          <Input autoComplete="off" placeholder={WHERE[kind].like} {...fields.place.control} />
        </Field>
        <Field label="Who you'll meet" optional className="@md:col-span-6" {...fields.people.around}>
          <Textarea
            rows={2}
            className="field-sizing-content min-h-16!"
            placeholder="Petra Salo, Team Lead"
            {...fields.people.control}
          />
        </Field>
        <Field label="Good to remember" optional className="@md:col-span-6" {...fields.notes.around}>
          <Textarea
            rows={2}
            className="field-sizing-content min-h-16!"
            placeholder="What to bring, what they'll go through, whom to ask for"
            {...fields.notes.control}
          />
        </Field>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {interview ? "Save" : "Add it"}
        </Button>
        <Dialog.Close asChild>
          <Button variant="ghost">Cancel</Button>
        </Dialog.Close>
        <FieldError>{formError}</FieldError>
      </div>
    </form>
  );
}

/** Add an interview from its invitation, or change one. */
export function InterviewDialog({
  applicationId,
  interview = null,
  open,
  onOpenChange,
}: {
  applicationId: string;
  /** The one to change. */
  interview?: Interview | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  useOnLeave(() => {
    if (open) onOpenChange(false);
  });
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <DialogPanel title={interview ? "Change the interview" : "Add an interview"} first={box} className="max-w-xl">
        <InterviewForm
          box={box}
          applicationId={applicationId}
          interview={interview}
          onDone={() => onOpenChange(false)}
        />
      </DialogPanel>
    </Dialog.Root>
  );
}
