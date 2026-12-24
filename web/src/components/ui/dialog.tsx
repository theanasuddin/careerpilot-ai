"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { LoaderCircle, X } from "lucide-react";
import { useState, type ReactNode, type RefObject } from "react";

import { cn } from "@/lib/cn";

import { Button } from "./button";
import { FieldError } from "./field";
import { useOnLeave } from "./use-on-leave";

type PanelProps = {
  title: string;
  description?: ReactNode;
  className?: string;
  /** Where the cursor starts. Without it, that's the button that closes the dialog. */
  first?: RefObject<HTMLElement | null>;
  /** For when the focus shouldn't go back to where it was. */
  onCloseAutoFocus?: (event: Event) => void;
  children: ReactNode;
};

/** The window itself: backdrop, title and a close button. Goes inside a Dialog.Root. */
export function DialogPanel(props: PanelProps) {
  return (
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-50 animate-fade bg-black/40 backdrop-blur-[2px]" />
      <Panel {...props} />
    </Dialog.Portal>
  );
}

function Panel({ title, description, className, first, onCloseAutoFocus, children }: PanelProps) {
  // This is only here while the dialog is open, so at first the focus is still where it was.
  const [from] = useState(whereTheyWere);

  return (
    <Dialog.Content
      {...(description ? {} : { "aria-describedby": undefined })}
      onOpenAutoFocus={(event) => {
        if (!first?.current) return;
        event.preventDefault();
        first.current.focus();
      }}
      onCloseAutoFocus={(event) => {
        onCloseAutoFocus?.(event);
        // Dialog.Root knows its own trigger, but not who else opened it.
        if (event.defaultPrevented || !from?.isConnected) return;
        event.preventDefault();
        from.focus();
      }}
      className={cn(
        "fixed left-1/2 top-[8dvh] z-50 max-h-[84dvh] w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 animate-pop overflow-y-auto rounded-xl bg-fill p-6 shadow-2xl ring-1 ring-line",
        className,
      )}
    >
      <div className="mb-5 flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1.5">
          <Dialog.Title className="text-lg font-semibold text-fg [overflow-wrap:anywhere]">{title}</Dialog.Title>
          {description ? (
            <Dialog.Description className="text-sm leading-relaxed text-fg-muted">
              {description}
            </Dialog.Description>
          ) : null}
        </div>
        <Dialog.Close className="rounded-md p-1 text-fg-muted hover:bg-surface hover:text-fg">
          <X className="size-4" aria-hidden="true" />
          <span className="sr-only">Close</span>
        </Dialog.Close>
      </div>
      {children}
    </Dialog.Content>
  );
}

/** What has the focus. The item of a menu is about to go, so there it's the menu's button. */
function whereTheyWere(): HTMLElement | null {
  const focused = document.activeElement as HTMLElement | null;
  const button = focused?.closest('[role="menu"]')?.getAttribute("aria-labelledby");
  return button ? document.getElementById(button) : focused;
}

/** Asks before something that can't be undone. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirm,
  pending,
  error,
  onConfirm,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: ReactNode;
  /** The button's words, such as "Delete". */
  confirm: string;
  pending: boolean;
  error?: string;
  onConfirm: () => void;
}) {
  useOnLeave(() => {
    if (open) onOpenChange(false);
  });

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <DialogPanel title={title} description={description} className="top-[20dvh] max-w-md">
        <FieldError>{error}</FieldError>
        <div className="mt-2 flex justify-end gap-2">
          <Dialog.Close asChild>
            <Button variant="ghost">Cancel</Button>
          </Dialog.Close>
          <Button onClick={onConfirm} disabled={pending}>
            {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            {confirm}
          </Button>
        </div>
      </DialogPanel>
    </Dialog.Root>
  );
}
