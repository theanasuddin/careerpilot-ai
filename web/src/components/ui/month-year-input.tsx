"use client";

import type { Ref } from "react";

import { MONTHS } from "@/lib/profile";

import { Input, Select } from "./field";

/**
 * A month and a year, or only a year: "2024-06" or "2024". CVs often leave the month out, and
 * the browser's own month picker can't. While someone types, the value may be incomplete,
 * such as "20" or "-06". Checking it is up to the form.
 */
export function MonthYearInput({
  id,
  label,
  value,
  onChange,
  disabled,
  invalid,
  describedBy,
  ref,
}: {
  id: string;
  /** For screen readers, such as "Start". */
  label: string;
  value: string;
  onChange: (next: string) => void;
  disabled?: boolean;
  invalid?: boolean;
  describedBy?: string;
  /** Of the year, which every date has. */
  ref?: Ref<HTMLInputElement>;
}) {
  const [year = "", month = ""] = value.split("-");

  function update(nextYear: string, nextMonth: string) {
    onChange(nextMonth ? `${nextYear}-${nextMonth}` : nextYear);
  }

  return (
    <div className="grid grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-2">
      <Select
        aria-label={`${label} month`}
        value={month}
        onChange={(event) => update(year, event.target.value)}
        disabled={disabled}
      >
        <option value="">Month</option>
        {MONTHS.map((name, index) => (
          <option key={name} value={String(index + 1).padStart(2, "0")}>
            {name}
          </option>
        ))}
      </Select>
      <Input
        ref={ref}
        id={id}
        inputMode="numeric"
        autoComplete="off"
        placeholder="Year"
        maxLength={4}
        value={year}
        onChange={(event) => update(event.target.value.replace(/\D/g, ""), month)}
        disabled={disabled}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        className="tabular-nums"
      />
    </div>
  );
}
