"use client";

import { Trash2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { titleOf } from "@/lib/agent";
import { useDeleteChat } from "@/lib/api/agent";
import type { ChatRef } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";

export function DeleteChat({
  chat,
  className,
  onDeleted,
}: {
  chat: Pick<ChatRef, "id" | "scheduled" | "goal" | "created_at">;
  className?: string;
  onDeleted?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const remove = useDeleteChat();
  return (
    <>
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Delete "${titleOf(chat)}"`}
        title="Delete"
        onClick={() => setOpen(true)}
        className={cn(className)}
      >
        <Trash2 aria-hidden="true" />
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) remove.reset();
        }}
        title="Delete this chat?"
        description={
          chat.scheduled
            ? "The picks and what you asked about them will be gone, also from Today. Jobs you saved stay on your board."
            : "The questions, the steps and the answers will be gone. Jobs it saved stay on your board."
        }
        confirm="Delete"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() =>
          remove.mutate(chat.id, {
            onSuccess: () => {
              setOpen(false);
              onDeleted?.();
            },
          })
        }
      />
    </>
  );
}
