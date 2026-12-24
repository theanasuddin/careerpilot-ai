"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ChevronDown, LogOut, MessageSquareText, Settings } from "lucide-react";
import Link from "next/link";

import { useInDemo } from "@/components/demo/use-in-demo";
import { useMessageDialog } from "@/components/messages/message-context";
import { Skeleton } from "@/components/ui/skeleton";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { useMe } from "@/lib/api/queries";
import { leaveDemo, signOut } from "@/lib/auth";

function initials(name: string | null | undefined, email: string | null | undefined): string {
  const source = name?.trim() || email?.split("@")[0] || "?";
  const parts = source.split(/[\s._-]+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : source.slice(0, 2);
  return letters.toUpperCase();
}

export function UserMenu({ onNavigate }: { onNavigate?: () => void }) {
  const { data: me, isPending } = useMe();
  const inDemo = useInDemo();
  const { setOpen: setMessageOpen } = useMessageDialog();

  if (isPending) {
    return (
      <div className="flex items-center gap-3 px-2 py-1.5">
        <Skeleton className="size-8 rounded-full" />
        <div className="flex-1 space-y-1.5">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-3 w-32" />
        </div>
      </div>
    );
  }

  const name = me?.profile.full_name;
  const email = me?.email;

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className="group flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-surface data-[state=open]:bg-surface">
        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-surface text-xs font-semibold text-fg ring-1 ring-line">
          {initials(name, email)}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-fg">{name || "Your account"}</span>
          <span className="block truncate text-xs text-fg-muted">{inDemo ? "Made up for the demo" : email}</span>
        </span>
        <ChevronDown
          className="size-4 shrink-0 text-fg-muted transition-transform group-data-[state=open]:-rotate-180"
          aria-hidden="true"
        />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content side="top" align="start" sideOffset={8} className={menuContentClasses}>
          <DropdownMenu.Item asChild className={menuItemClasses} onSelect={onNavigate}>
            <Link href="/settings">
              <Settings className="size-4" aria-hidden="true" />
              Settings
            </Link>
          </DropdownMenu.Item>
          {inDemo ? null : (
            <DropdownMenu.Item
              className={menuItemClasses}
              onSelect={() => {
                onNavigate?.();
                setMessageOpen(true);
              }}
            >
              <MessageSquareText className="size-4" aria-hidden="true" />
              Send feedback
            </DropdownMenu.Item>
          )}
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.Item className={menuItemClasses} onSelect={() => void (inDemo ? leaveDemo() : signOut())}>
            <LogOut className="size-4" aria-hidden="true" />
            {inDemo ? "Leave the demo" : "Sign out"}
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
