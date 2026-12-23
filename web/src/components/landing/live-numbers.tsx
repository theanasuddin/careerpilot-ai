import { PulseDot } from "@/components/ui/pulse-dot";
import { readNumbers } from "@/lib/api/numbers";

/** What the job boards hold right now. Without an answer from the API there's nothing here. */
export async function LiveNumbers() {
  const numbers = await readNumbers();
  if (!numbers) return null;
  const facts = [
    { value: numbers.open_jobs.toLocaleString("en"), label: "open jobs right now", live: true },
    { value: numbers.employers.toLocaleString("en"), label: "employers' own job boards" },
    { value: "Every 4 h", label: "each board is read again" },
  ];
  return (
    <ul className="grid gap-px overflow-hidden rounded-xl bg-line ring-1 ring-line sm:grid-cols-3" aria-label="Right now">
      {facts.map(({ value, label, live }) => (
        <li key={label} className="flex items-baseline gap-3 bg-fill px-5 py-4 sm:block sm:space-y-1 md:px-6 md:py-5">
          <p className="flex items-center gap-2.5 text-2xl font-semibold tracking-tight tabular-nums max-sm:min-w-28">
            {value}
            {live ? <PulseDot /> : null}
          </p>
          <p className="text-sm text-fg-muted">{label}</p>
        </li>
      ))}
    </ul>
  );
}
