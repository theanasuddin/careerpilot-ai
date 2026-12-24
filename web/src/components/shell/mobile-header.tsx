"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Menu, Search, X } from "lucide-react";

import { Logo } from "@/components/brand/logo";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { useOpenState } from "@/components/ui/use-open-state";

import { SETTINGS_NAV } from "./nav-items";
import { NavLink, NavList } from "./nav-list";
import { usePalette } from "./palette-context";
import { UserMenu } from "./user-menu";

const iconButton =
  "grid size-9 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface hover:text-fg";

export function MobileHeader() {
  const [open, setOpen] = useOpenState();
  const { setOpen: setPaletteOpen } = usePalette();
  const close = () => setOpen(false);

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-fill/85 px-4 backdrop-blur lg:hidden">
      <Logo href="/today" />
      <div className="flex items-center gap-1">
        <button type="button" className={iconButton} onClick={() => setPaletteOpen(true)} aria-label="Search or jump to">
          <Search className="size-5" aria-hidden="true" />
        </button>
        <Dialog.Root open={open} onOpenChange={setOpen}>
          <Dialog.Trigger className={iconButton} aria-label="Open menu">
            <Menu className="size-5" aria-hidden="true" />
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-50 animate-fade bg-black/40" />
            <Dialog.Content
              aria-describedby={undefined}
              className="fixed inset-y-0 right-0 z-50 flex w-[min(20rem,85vw)] animate-fade flex-col gap-6 bg-fill px-4 py-5 shadow-2xl ring-1 ring-line"
            >
              <div className="flex items-center justify-between">
                <Dialog.Title className="px-2 text-sm font-medium text-fg-muted">Menu</Dialog.Title>
                <Dialog.Close className={iconButton} aria-label="Close menu">
                  <X className="size-5" aria-hidden="true" />
                </Dialog.Close>
              </div>
              <NavList onNavigate={close} />
              <div className="mt-auto space-y-3">
                <NavLink item={SETTINGS_NAV} onNavigate={close} />
                <div className="px-1">
                  <ThemeMenu />
                </div>
                <div className="border-t border-line pt-3">
                  <UserMenu onNavigate={close} />
                </div>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
    </header>
  );
}
