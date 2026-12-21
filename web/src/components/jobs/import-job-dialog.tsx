"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Link2, LoaderCircle, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { describedBy, Field, Input } from "@/components/ui/field";
import { ApiError } from "@/lib/api/errors";
import { useImportJob } from "@/lib/api/queries";

export function ImportJobDialog() {
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const importJob = useImportJob();
  const router = useRouter();
  const id = useId();

  const error =
    importJob.error instanceof ApiError
      ? importJob.error.fields.url ?? importJob.error.message
      : importJob.error
        ? "Something went wrong. Try again."
        : undefined;

  function onOpenChange(next: boolean) {
    setOpen(next);
    if (!next) {
      setUrl("");
      importJob.reset();
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!url.trim()) return;
    importJob.mutate(url.trim(), {
      onSuccess: (job) => {
        setOpen(false);
        router.push(`/jobs/${job.id}`);
      },
    });
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Trigger asChild>
        <Button variant="secondary" size="sm">
          <Link2 aria-hidden="true" />
          Add a job by link
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 animate-fade bg-black/40 backdrop-blur-[2px]" />
        <Dialog.Content className="fixed left-1/2 top-[14vh] z-50 w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 animate-pop rounded-xl bg-fill p-6 shadow-2xl ring-1 ring-line">
          <div className="mb-5 flex items-start justify-between gap-4">
            <div className="space-y-1.5">
              <Dialog.Title className="text-lg font-semibold text-fg">Add a job by link</Dialog.Title>
              <Dialog.Description className="text-sm leading-relaxed text-fg-muted">
                Paste the link to a job ad on Greenhouse, Lever, Ashby, Recruitee or Teamtailor. The
                employer&apos;s other openings come along with it.
              </Dialog.Description>
            </div>
            <Dialog.Close className="rounded-md p-1 text-fg-muted hover:bg-surface hover:text-fg">
              <X className="size-4" aria-hidden="true" />
              <span className="sr-only">Close</span>
            </Dialog.Close>
          </div>
          <form onSubmit={submit} className="space-y-5" noValidate>
            <Field id={id} label="Job link" error={error}>
              <Input
                id={id}
                type="url"
                inputMode="url"
                autoComplete="off"
                placeholder="https://jobs.ashbyhq.com/company/..."
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                disabled={importJob.isPending}
                {...describedBy(id, { error })}
              />
            </Field>
            <div className="flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button variant="ghost">Cancel</Button>
              </Dialog.Close>
              <Button type="submit" disabled={importJob.isPending || !url.trim()}>
                {importJob.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
                {importJob.isPending ? "Adding" : "Add job"}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
