import type { SourceLine } from "@/lib/api/client";

/** Lines of an ad or a profile that something rests on. Goes inside a <dl>. */
export function SourceLines({ from, lines }: { from: string; lines: SourceLine[] }) {
  if (!lines.length) return null;
  return (
    <div className="space-y-1">
      <dt className="text-xs font-medium text-fg">{from}</dt>
      {lines.map((line) => (
        <dd key={`${line.where}-${line.text}`} className="text-xs leading-relaxed text-fg-muted [overflow-wrap:anywhere]">
          &ldquo;{line.text}&rdquo;{line.where ? <span className="text-fg-muted">, {line.where}</span> : null}
        </dd>
      ))}
    </div>
  );
}
