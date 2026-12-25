import { TimelineItem } from "@/components/ui/timeline-item";
import type { Help } from "@/lib/api/client";

/** Lines with the same label stand together. */
function inParts(points: Help[]): (Pick<Help, "kind" | "label"> & { lines: Help[] })[] {
  const parts: ReturnType<typeof inParts> = [];
  for (const point of points) {
    const last = parts.at(-1);
    if (last?.label === point.label && last.kind === point.kind) last.lines.push(point);
    else parts.push({ kind: point.kind, label: point.label, lines: [point] });
  }
  return parts;
}

/** What an answer can be made of, in the order to say it. A filled dot is something that the
 * profile or the ad has, and an empty one is what only they can add. */
export function Outline({ points }: { points: Help[] }) {
  const parts = inParts(points);
  return (
    <ol>
      {parts.map(({ kind, label, lines }, index) => (
        <TimelineItem key={index} dot={kind === "you" ? "off" : "done"} last={index === parts.length - 1}>
          <p className="text-sm text-fg-muted">
            {label}
            {kind === "you" ? <span className="sr-only"> (only you know)</span> : null}
          </p>
          {lines.map(({ text, where }) => (
            <div key={text} className="mt-1 text-sm leading-relaxed [overflow-wrap:anywhere]">
              <p className={kind === "you" ? "text-fg-muted" : "text-fg"}>
                {kind === "say" ? <>&ldquo;{text}&rdquo;</> : text}
              </p>
              {where ? <p className="text-xs text-fg-muted">{where}</p> : null}
            </div>
          ))}
        </TimelineItem>
      ))}
    </ol>
  );
}
