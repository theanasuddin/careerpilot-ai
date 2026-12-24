"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ArrowUpDown, Check, ChevronDown, MapPin, X } from "lucide-react";
import Link from "next/link";

import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { cn } from "@/lib/cn";

export type FilterOption = { value: string; label: string; count?: number };

const triggerClasses =
  "inline-flex h-9 items-center gap-1.5 rounded-full px-3.5 text-sm ring-1 ring-inset transition-colors data-[state=open]:ring-hue/60";
const triggerOn = "bg-hue/10 text-fg ring-hue/60";
const triggerOff = "bg-surface text-fg-muted ring-line hover:text-fg hover:ring-field";

function Trigger({ label, selected }: { label: string; selected: string | null }) {
  return (
    <DropdownMenu.Trigger
      className={cn(triggerClasses, selected ? triggerOn : triggerOff)}
    >
      {label}
      {selected ? <span className="font-medium text-fg">{selected}</span> : null}
      <ChevronDown className="size-3.5" aria-hidden="true" />
    </DropdownMenu.Trigger>
  );
}

function Count({ count }: { count?: number }) {
  if (count === undefined) return null;
  return <span className="ml-auto pl-4 text-xs tabular-nums">{count.toLocaleString("en")}</span>;
}

/** A dropdown of checkboxes. The menu stays open so several can be ticked in a row. */
export function MultiFilterMenu({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: FilterOption[];
  value: string[];
  onChange: (next: string[]) => void;
}) {
  const chosen = options.filter((option) => value.includes(option.value));
  const summary =
    value.length === 0 ? null : value.length === 1 ? (chosen[0]?.label ?? value[0]) : `${value.length}`;
  return (
    <DropdownMenu.Root modal={false}>
      <Trigger label={label} selected={summary} />
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="start"
          sideOffset={6}
          className={cn(menuContentClasses, "max-h-88 min-w-56 overflow-y-auto")}
        >
          {options.length === 0 ? (
            <p className="px-3 py-2 text-sm text-fg-muted">Nothing to pick yet</p>
          ) : null}
          {options.map((option) => (
            <DropdownMenu.CheckboxItem
              key={option.value}
              checked={value.includes(option.value)}
              onCheckedChange={(checked) =>
                onChange(checked ? [...value, option.value] : value.filter((v) => v !== option.value))
              }
              onSelect={(event) => event.preventDefault()}
              className={menuItemClasses}
            >
              <span className="grid size-4 place-items-center">
                <DropdownMenu.ItemIndicator>
                  <Check className="size-3.5" aria-hidden="true" />
                </DropdownMenu.ItemIndicator>
              </span>
              {option.label}
              <Count count={option.count} />
            </DropdownMenu.CheckboxItem>
          ))}
          {value.length ? (
            <>
              <DropdownMenu.Separator className="my-1 h-px bg-line" />
              <DropdownMenu.Item className={menuItemClasses} onSelect={() => onChange([])}>
                <span className="size-4" />
                Clear
              </DropdownMenu.Item>
            </>
          ) : null}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function RadioItems({ options }: { options: FilterOption[] }) {
  return options.map((option) => (
    <DropdownMenu.RadioItem key={option.value} value={option.value} className={menuItemClasses}>
      <span className="grid size-4 place-items-center">
        <DropdownMenu.ItemIndicator>
          <Check className="size-3.5" aria-hidden="true" />
        </DropdownMenu.ItemIndicator>
      </span>
      {option.label}
    </DropdownMenu.RadioItem>
  ));
}

/** A dropdown with one choice, plus "Any". */
export function SingleFilterMenu({
  label,
  anyLabel,
  options,
  value,
  onChange,
}: {
  label: string;
  anyLabel: string;
  options: FilterOption[];
  value: string | null;
  onChange: (next: string | null) => void;
}) {
  const chosen = options.find((option) => option.value === value);
  return (
    <DropdownMenu.Root modal={false}>
      <Trigger label={label} selected={chosen ? chosen.label : null} />
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={6} className={cn(menuContentClasses, "min-w-48")}>
          <DropdownMenu.RadioGroup
            value={value ?? ""}
            onValueChange={(next) => onChange(next === "" ? null : next)}
          >
            <RadioItems options={[{ value: "", label: anyLabel }, ...options]} />
          </DropdownMenu.RadioGroup>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

/** Narrows the list to the places from Settings, or widens it again. */
export function PlacesToggle({ pressed, onChange }: { pressed: boolean; onChange: (pressed: boolean) => void }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={() => onChange(!pressed)}
      className={cn(triggerClasses, pressed ? triggerOn : triggerOff)}
    >
      {pressed ? (
        <Check className="size-3.5 text-accent-text" aria-hidden="true" />
      ) : (
        <MapPin className="size-3.5" aria-hidden="true" />
      )}
      In my places
    </button>
  );
}

/** In place of the one above while someone hasn't said where they want to work. */
export function SetPlaces() {
  return (
    <Link href="/settings#preferences" className={cn(triggerClasses, triggerOff)}>
      <MapPin className="size-3.5" aria-hidden="true" />
      Set your places
    </Link>
  );
}

/** A filter that came with a link and has no menu. Pressing it takes it away. */
export function LinkedFilter({ children, onRemove }: { children: string; onRemove: () => void }) {
  return (
    <button type="button" onClick={onRemove} className={cn(triggerClasses, triggerOn)}>
      <span className="sr-only">Remove the filter: </span>
      {children}
      <X className="size-3.5 text-fg-muted" aria-hidden="true" />
    </button>
  );
}

/** The order of the list. */
export function SortMenu<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (next: T) => void;
}) {
  const chosen = options.find((option) => option.value === value);
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger className="inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-md px-2 text-sm text-fg-muted transition-colors hover:text-fg data-[state=open]:text-fg">
        <ArrowUpDown className="size-3.5" aria-hidden="true" />
        <span className="sr-only">Order: </span>
        {chosen?.label}
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={6} className={cn(menuContentClasses, "min-w-48")}>
          <DropdownMenu.RadioGroup value={value} onValueChange={(next) => onChange(next as T)}>
            <RadioItems options={options} />
          </DropdownMenu.RadioGroup>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
