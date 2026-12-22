"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Ellipsis } from "lucide-react";

import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import type { WrittenText } from "@/lib/api/client";

/** What people need now and then: another draft, the other version, or no letter at all. */
export function LetterMenu({
  letter,
  onNew,
  onGoBack,
  onDelete,
}: {
  letter: WrittenText;
  onNew: () => void;
  onGoBack: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        aria-label="More for this letter"
        title="More"
        className="grid size-8 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface hover:text-fg data-[state=open]:bg-surface data-[state=open]:text-fg"
      >
        <Ellipsis className="size-4" aria-hidden="true" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={menuContentClasses}>
          <DropdownMenu.Item className={menuItemClasses} onSelect={onNew}>
            Write a new draft
          </DropdownMenu.Item>
          {letter.has_previous ? (
            <DropdownMenu.Item className={menuItemClasses} onSelect={onGoBack}>
              Switch to the other version
            </DropdownMenu.Item>
          ) : null}
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.Item className={menuItemClasses} onSelect={onDelete}>
            Delete the letter
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
