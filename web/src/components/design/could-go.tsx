import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import type { CouldGo as Group } from "@/lib/design";

/** What someone could take off their CV, with the reasons. Once it's off, the same button puts it
 * back, so the keyboard stays where it was. */
export function CouldGo({
  says,
  groups,
  isOff = false,
  onPress,
  onChoose,
}: {
  says: string;
  groups: Group[];
  isOff?: boolean;
  onPress: () => void;
  /** To where they can pick what goes. */
  onChoose?: () => void;
}) {
  const it = groups.flatMap(({ names }) => names).length === 1 ? "it" : "them";
  return (
    <div className="space-y-3 rounded-lg p-4 text-sm ring-1 ring-line">
      <p role="status" className="text-fg">
        {says}
      </p>
      <ul className="space-y-3">
        {groups.map(({ why, names }) => (
          <li key={why} className="space-y-1.5">
            <p className="flex flex-wrap gap-1.5">
              {names.map((name, index) => (
                <Chip key={index} tone="plain" className="[overflow-wrap:anywhere]">
                  {name}
                </Chip>
              ))}
            </p>
            {why ? <p className="text-xs leading-relaxed text-fg-muted">{why}</p> : null}
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={onPress}>
          {isOff ? `Put ${it} back` : `Take ${it} off`}
        </Button>
        {onChoose ? (
          <Button size="sm" variant="ghost" onClick={onChoose}>
            Choose myself
          </Button>
        ) : null}
      </div>
    </div>
  );
}
