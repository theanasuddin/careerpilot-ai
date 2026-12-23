"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircle, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type ClipboardEvent, type FormEvent } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { DialogPanel } from "@/components/ui/dialog";
import { describedBy, Field, FieldError, Input, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { Job } from "@/lib/api/client";
import { ApiError, messageOf } from "@/lib/api/errors";
import { useAddToBoard } from "@/lib/api/applications";
import { useImportJob, usePasteJob } from "@/lib/api/queries";
import { isWebAddress } from "@/lib/profile";

type Way = "link" | "text";

const WAYS: { value: Way; label: string }[] = [
  { value: "link", label: "From a link" },
  { value: "text", label: "Paste the ad" },
];

function Buttons({ pending, disabled }: { pending: boolean; disabled?: boolean }) {
  return (
    <div className="flex justify-end gap-2">
      <Dialog.Close asChild>
        <Button variant="ghost">Cancel</Button>
      </Dialog.Close>
      <Button type="submit" disabled={pending || disabled}>
        {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        {pending ? "Adding" : "Add job"}
      </Button>
    </div>
  );
}

function LinkForm({ onAdded }: { onAdded: (job: Job) => void }) {
  const [url, setUrl] = useState("");
  const add = useImportJob();
  const refused = add.error instanceof ApiError && add.error.code === "demo";
  const error = add.error instanceof ApiError ? (add.error.fields.url ?? add.error.message) : messageOf(add.error);
  const hint =
    "Works for ads on Greenhouse, Lever, Ashby, Recruitee and Teamtailor. The employer's other openings come along with it.";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (url.trim()) add.mutate(url.trim(), { onSuccess: onAdded });
  }

  return (
    <form onSubmit={submit} className="space-y-5" noValidate>
      <Field id="job-link" label="Job link" hint={hint} error={refused ? undefined : error}>
        <Input
          id="job-link"
          type="url"
          inputMode="url"
          autoComplete="off"
          placeholder="https://jobs.ashbyhq.com/company/..."
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          disabled={add.isPending}
          {...describedBy("job-link", { hint, error: refused ? undefined : error })}
        />
      </Field>
      {refused ? <Problem error={add.error} /> : null}
      <Buttons pending={add.isPending} disabled={!url.trim()} />
    </form>
  );
}

const pasteSchema = z.object({
  title: z.string().trim().min(2, "Add the job title.").max(200, "Keep it under 200 characters."),
  company: z.string().trim().min(1, "Add the employer.").max(120, "Keep it under 120 characters."),
  location: z.string().trim().max(120, "Keep it under 120 characters."),
  url: z
    .string()
    .trim()
    .max(500, "This link is too long.")
    .refine((value) => value === "" || isWebAddress(value), "This doesn't look like a web address."),
  text: z.string().trim().min(1, "Paste the text of the ad.").max(60_000, "This is too long for a job ad."),
});

type PasteValues = z.infer<typeof pasteSchema>;

const FIELDS = ["title", "company", "location", "url", "text"] as const;
const LONGEST_HTML = 1_000_000;

function sameText(a: string, b: string): boolean {
  const plain = (value: string) => value.replace(/\s+/g, " ").trim();
  return plain(a) === plain(b);
}

function PasteForm({ onAdded }: { onAdded: (job: Job) => void }) {
  const add = usePasteJob();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<PasteValues>({
    resolver: zodResolver(pasteSchema),
    defaultValues: { title: "", company: "", location: "", url: "", text: "" },
  });

  // Browsers copy the formatting along with the text. It says which lines are headings and
  // bullets, so send it too, as long as the box still holds what was pasted.
  const [pasted, setPasted] = useState({ text: "", html: "" });
  function onPaste(event: ClipboardEvent) {
    const html = event.clipboardData.getData("text/html");
    setPasted({
      text: event.clipboardData.getData("text/plain"),
      html: html.length <= LONGEST_HTML ? html : "",
    });
  }

  async function submit(values: PasteValues) {
    setFormError(null);
    try {
      onAdded(
        await add.mutateAsync({
          ...values,
          location: values.location || null,
          url: values.url || null,
          html: pasted.html && sameText(pasted.text, values.text) ? pasted.html : null,
        }),
      );
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
    }
  }

  const error = (name: keyof PasteValues) => errors[name]?.message;
  const textHint = "Copy the whole ad from its page. Only you will see it.";

  return (
    <form onSubmit={handleSubmit(submit)} className="space-y-5" noValidate>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field id="ad-title" label="Job title" error={error("title")}>
          <Input id="ad-title" {...register("title")} {...describedBy("ad-title", { error: error("title") })} />
        </Field>
        <Field id="ad-company" label="Employer" error={error("company")}>
          <Input id="ad-company" {...register("company")} {...describedBy("ad-company", { error: error("company") })} />
        </Field>
        <Field id="ad-location" label="Place" optional error={error("location")}>
          <Input
            id="ad-location"
            placeholder="Tampere, Finland"
            {...register("location")}
            {...describedBy("ad-location", { error: error("location") })}
          />
        </Field>
        <Field id="ad-url" label="Link to the ad" optional error={error("url")}>
          <Input
            id="ad-url"
            type="url"
            inputMode="url"
            {...register("url")}
            {...describedBy("ad-url", { error: error("url") })}
          />
        </Field>
      </div>
      <Field id="ad-text" label="Text of the ad" hint={textHint} error={error("text")}>
        <Textarea
          id="ad-text"
          rows={9}
          {...register("text")}
          onPaste={onPaste}
          {...describedBy("ad-text", { hint: textHint, error: error("text") })}
        />
      </Field>
      <FieldError>{formError}</FieldError>
      <Buttons pending={add.isPending} />
    </form>
  );
}

/** With `toBoard` the job is saved too, and its application opens instead of the ad. */
export function AddJobDialog({ toBoard = false }: { toBoard?: boolean }) {
  const [open, setOpen] = useState(false);
  // The demo opens no links.
  const inDemo = useInDemo();
  const [chosen, setChosen] = useState<Way | null>(null);
  const way = chosen ?? (inDemo ? "text" : "link");
  const router = useRouter();
  const save = useAddToBoard();
  useOnLeave(() => setOpen(false));

  function onAdded(job: Job) {
    const show = (href: string) => {
      setOpen(false);
      router.push(href);
    };
    if (!toBoard) return show(`/jobs/${job.id}`);
    save.mutate(job.id, {
      onSuccess: ({ id }) => show(`/applications/${id}`),
      // The job is in, so its own page is the next best place. It can be saved from there.
      onError: () => show(`/jobs/${job.id}`),
    });
  }

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="secondary" size="sm">
          <Plus aria-hidden="true" />
          Add a job
        </Button>
      </Dialog.Trigger>
      <DialogPanel
        title="Add a job"
        description={
          toBoard
            ? "For an ad you found yourself, or a job you've applied to already. You can say how far along you are once it's in."
            : "For an ad you found yourself. CareerPilot reads what it asks for right away."
        }
        className="max-w-xl"
      >
        <div className="space-y-6">
          <SingleChoiceChips
            name="way"
            legend="How do you want to add it?"
            options={WAYS}
            value={way}
            onChange={setChosen}
          />
          {way === "link" ? <LinkForm onAdded={onAdded} /> : <PasteForm onAdded={onAdded} />}
        </div>
      </DialogPanel>
    </Dialog.Root>
  );
}
