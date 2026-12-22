"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Ellipsis } from "lucide-react";

import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import type { WrittenText } from "@/lib/api/client";

/** What people need now and then: another draft, the other version, or nothing at all. */
export function TextMenu({
  text,
  onNew,
  onGoBack,
  onDelete,
}: {
  text: WrittenText;
  /** Left out for what only the person can write. */
  onNew?: () => void;
  onGoBack: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        aria-label={text.kind === "letter" ? "More for this letter" : "More for this answer"}
        title="More"
        className="grid size-8 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface hover:text-fg data-[state=open]:bg-surface data-[state=open]:text-fg"
      >
        <Ellipsis className="size-4" aria-hidden="true" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={menuContentClasses}>
          {onNew ? (
            <DropdownMenu.Item className={menuItemClasses} onSelect={onNew}>
              Write a new draft
            </DropdownMenu.Item>
          ) : null}
          {text.has_previous ? (
            <DropdownMenu.Item className={menuItemClasses} onSelect={onGoBack}>
              Switch to the other version
            </DropdownMenu.Item>
          ) : null}
          {onNew || text.has_previous ? <DropdownMenu.Separator className="my-1 h-px bg-line" /> : null}
          <DropdownMenu.Item className={menuItemClasses} onSelect={onDelete}>
            {text.kind === "letter" ? "Delete the letter" : "Delete the question"}
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
