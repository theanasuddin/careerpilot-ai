import { Button } from "@/components/ui/button";
import type { DesignPreview } from "@/lib/api/client";
import { inPages, suggestion } from "@/lib/design";

/** How many pages would suit them better, with a button that does it. When no size of type helps,
 * the button leads to what they could do without. */
export function Suggestion({
  advice,
  toDo,
  onTake,
  onFewer,
}: {
  advice: NonNullable<DesignPreview["advice"]>;
  /** What the button says when something has to go. */
  toDo: string;
  onTake: (pages: number) => void;
  onFewer: () => void;
}) {
  const { pages } = advice;
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-lg bg-surface px-4 py-3 ring-1 ring-line">
      <p className="min-w-0 flex-1 basis-60 text-fg">{suggestion(advice)}</p>
      <Button size="sm" variant="secondary" onClick={() => (pages ? onTake(pages) : onFewer())}>
        {pages ? `Make it ${inPages(pages)}` : toDo}
      </Button>
    </div>
  );
}
