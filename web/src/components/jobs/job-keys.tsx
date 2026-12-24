"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Check, Keyboard } from "lucide-react";
import { useEffect, useEffectEvent, useSyncExternalStore, type RefObject } from "react";

import { Kbd } from "@/components/ui/kbd";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";

const KEYS = [
  ["J", "The next job"],
  ["K", "The one before"],
  ["Enter", "Open it"],
  ["S", "Save it"],
  ["X", "Not for me"],
] as const;

/** Focuses the link of a job, which also shows where they are and lets Enter open it. */
function goTo(card: HTMLElement | undefined) {
  card?.querySelector<HTMLElement>("[data-key=enter]")?.focus({ preventScroll: true });
  card?.scrollIntoView({ block: "nearest" });
}

/**
 * J and K go through a list of jobs, and S and X press the buttons of the one they're at.
 * `onEnd` is for when J has nowhere left to go.
 */
export function useJobKeys(list: RefObject<HTMLElement | null>, on: boolean, onEnd?: () => void) {
  const pressed = useEffectEvent((event: KeyboardEvent) => {
    if (!on || event.ctrlKey || event.metaKey || event.altKey) return;
    // Someone's typing, or a menu or a dialog is open.
    if ((event.target as HTMLElement).closest("input, textarea, select, [role=dialog], [role=menu]")) return;
    const cards = [...(list.current?.querySelectorAll<HTMLElement>("[data-job]") ?? [])];
    const here = cards.findIndex((card) => card.contains(document.activeElement));
    const key = event.key.toLowerCase();
    if (key === "j" || key === "k") {
      const inView = cards.findIndex((card) => card.getBoundingClientRect().top >= 0);
      const next = here === -1 ? Math.max(inView, 0) : here + (key === "j" ? 1 : -1);
      if (next < cards.length) goTo(cards[next]);
      else onEnd?.();
    } else if ((key === "s" || key === "x") && !event.repeat) {
      const button = cards[here]?.querySelector<HTMLElement>(`[data-key=${key}]`);
      if (!button) return;
      // A job that's turned down leaves the list, and the focus would go with it.
      if (key === "x") goTo(cards[here + 1] ?? cards[here - 1]);
      button.click();
    } else {
      return;
    }
    event.preventDefault();
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => pressed(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
}

const STORED = "job-keys";
const CHANGED = "careerpilot:job-keys";

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGED, onChange);
  return () => window.removeEventListener(CHANGED, onChange);
}

function areOn(): boolean {
  try {
    return localStorage.getItem(STORED) !== "off";
  } catch {
    return true;
  }
}

/** Whether this browser has the keys on. Someone who steers by voice may want them off, because
 * software for that types letters. */
export function useKeysOn(): boolean {
  return useSyncExternalStore(subscribe, areOn, () => true);
}

function turn(on: boolean) {
  try {
    if (on) localStorage.removeItem(STORED);
    else localStorage.setItem(STORED, "off");
  } catch {
    // Private windows can refuse storage.
  }
  window.dispatchEvent(new Event(CHANGED));
}

/** What the keys do, and a way to turn them off. There's none for phones. */
export function KeysMenu() {
  const on = useKeysOn();
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        title="Keys for this list"
        className="hidden size-8 place-items-center rounded-md text-fg-muted transition-colors hover:text-fg data-[state=open]:text-fg pointer-fine:grid"
      >
        <Keyboard className="size-4" aria-hidden="true" />
        <span className="sr-only">Keys for this list</span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={6} className={menuContentClasses}>
          <dl className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1.5 px-3 py-2 text-sm">
            {KEYS.map(([key, does]) => (
              <div key={key} className="contents">
                <dt>
                  <Kbd>{key}</Kbd>
                </dt>
                <dd className="text-fg-muted">{does}</dd>
              </div>
            ))}
          </dl>
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.CheckboxItem
            checked={on}
            onCheckedChange={turn}
            onSelect={(event) => event.preventDefault()}
            className={menuItemClasses}
          >
            <span className="grid size-4 place-items-center">
              <DropdownMenu.ItemIndicator>
                <Check className="size-3.5" aria-hidden="true" />
              </DropdownMenu.ItemIndicator>
            </span>
            Use these keys
          </DropdownMenu.CheckboxItem>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
