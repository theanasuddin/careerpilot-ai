"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Pencil } from "lucide-react";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { factsOfJob } from "@/lib/adding";
import { useCorrectJob } from "@/lib/api/adding";
import type { Job } from "@/lib/api/client";

import { FactsForm } from "./facts-form";

/** For a job of one's own: what it says about itself can be put right at any time. */
export function CorrectJob({ job }: { job: Job }) {
  const [open, setOpen] = useState(false);
  const correct = useCorrectJob(job.id);
  const facts = useMemo(() => factsOfJob(job), [job]);
  useOnLeave(() => setOpen(false));

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="secondary">
          <Pencil aria-hidden="true" />
          Correct
        </Button>
      </Dialog.Trigger>
      <DialogPanel
        title="Correct this job"
        description="The score follows what you say here. The ad's text stays as it is."
        className="max-w-xl!"
      >
        <FactsForm
          facts={facts}
          said={{ closes_on: job.closing_text, salary: job.salary_text }}
          submitLabel="Save"
          pendingLabel="Saving"
          onSubmit={async (next) => {
            await correct.mutateAsync(next);
            setOpen(false);
          }}
          beside={
            <Dialog.Close asChild>
              <Button variant="ghost">Cancel</Button>
            </Dialog.Close>
          }
        />
      </DialogPanel>
    </Dialog.Root>
  );
}
