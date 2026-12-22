"use client";

import { ConfirmDialog } from "@/components/ui/dialog";
import { useRemoveApplication } from "@/lib/api/applications";
import type { Application } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";

/** Asks before an application goes, with whatever is in it. */
export function RemoveDialog({
  application,
  open,
  onOpenChange,
  onRemoved,
}: {
  application: Application;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onRemoved?: () => void;
}) {
  const remove = useRemoveApplication();
  const { job, started } = application;
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) remove.reset();
      }}
      title={`Remove ${job.title}?`}
      description={
        started
          ? "Its notes, dates and history will be gone. To keep them, close it instead. The job itself stays on the Jobs page."
          : "It leaves this board. The job itself stays on the Jobs page."
      }
      confirm="Remove"
      pending={remove.isPending || remove.isSuccess}
      error={messageOf(remove.error)}
      onConfirm={() =>
        remove.mutate(application, {
          onSuccess: () => {
            onOpenChange(false);
            onRemoved?.();
          },
        })
      }
    />
  );
}
