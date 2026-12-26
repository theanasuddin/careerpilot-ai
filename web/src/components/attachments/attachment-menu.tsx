"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Download, Ellipsis, Trash2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { useDeleteAttachment } from "@/lib/api/attachments";
import type { Attachment } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";

/** Asks before a document is gone for good. */
export function DeleteAttachment({
  attachment,
  open,
  onOpenChange,
  onDeleted,
}: {
  attachment: Attachment;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDeleted?: () => void;
}) {
  const remove = useDeleteAttachment();
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) remove.reset();
      }}
      title={`Delete ${attachment.label}?`}
      description="This deletes the file, and can't be undone. What it added to your profile stays there."
      confirm="Delete"
      pending={remove.isPending}
      error={messageOf(remove.error)}
      onConfirm={() =>
        remove.mutate(attachment.id, {
          onSuccess: () => {
            onOpenChange(false);
            onDeleted?.();
          },
        })
      }
    />
  );
}

/** What else can be done with a document in the list. */
export function AttachmentMenu({ attachment, onDownload }: { attachment: Attachment; onDownload: () => void }) {
  const [deleting, setDeleting] = useState(false);
  return (
    <>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger asChild>
          <Button
            variant="ghost"
            size="icon"
            className="relative z-10 -mr-1 -mt-1"
            aria-label={`More for ${attachment.label}`}
          >
            <Ellipsis aria-hidden="true" />
          </Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={cn(menuContentClasses, "[&_svg]:size-4")}>
            <DropdownMenu.Item onSelect={onDownload} className={menuItemClasses}>
              <Download aria-hidden="true" />
              Download the PDF
            </DropdownMenu.Item>
            <DropdownMenu.Item onSelect={() => setDeleting(true)} className={menuItemClasses}>
              <Trash2 aria-hidden="true" />
              Delete
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <DeleteAttachment attachment={attachment} open={deleting} onOpenChange={setDeleting} />
    </>
  );
}
