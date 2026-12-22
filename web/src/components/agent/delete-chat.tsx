"use client";

import { Trash2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { useDeleteChat } from "@/lib/api/agent";
import type { ChatRef } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";

export function DeleteChat({
  chat,
  className,
  onDeleted,
}: {
  chat: Pick<ChatRef, "id" | "goal">;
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
        aria-label={`Delete "${chat.goal}"`}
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
        description="The questions, the steps and the answers will be gone. Jobs it saved stay with your saved jobs."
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
