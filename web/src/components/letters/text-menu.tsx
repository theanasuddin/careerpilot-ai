"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Ellipsis } from "lucide-react";
import Link from "next/link";

import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import type { WrittenText } from "@/lib/api/client";

/** What people need now and then: another draft, the other version, or nothing at all. */
export function TextMenu({
  text,
  compareHref,
  onNew,
  onOther,
  onGoBack,
  onDelete,
}: {
  text: WrittenText;
  /** Where the two versions stand side by side. Left out for an answer, which is short enough. */
  compareHref?: string;
  /** Left out for what only the person can write. */
  onNew?: () => void;
  /** Have one written that begins differently, to choose from. */
  onOther?: () => void;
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
          {onOther ? (
            <DropdownMenu.Item className={menuItemClasses} onSelect={onOther}>
              Write one that begins differently
            </DropdownMenu.Item>
          ) : null}
          {text.before && compareHref ? (
            <DropdownMenu.Item className={menuItemClasses} asChild>
              <Link href={compareHref}>Compare the two versions</Link>
            </DropdownMenu.Item>
          ) : null}
          {text.before ? (
            <DropdownMenu.Item className={menuItemClasses} onSelect={onGoBack}>
              Switch to the other version
            </DropdownMenu.Item>
          ) : null}
          {onNew || text.before ? <DropdownMenu.Separator className="my-1 h-px bg-line" /> : null}
          <DropdownMenu.Item className={menuItemClasses} onSelect={onDelete}>
            {text.kind === "letter" ? "Delete the letter" : "Delete the question"}
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
