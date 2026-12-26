import { useInDemo } from "@/components/demo/use-in-demo";
import type { WorkKind } from "@/lib/api/client";
import { useModelChoices } from "@/lib/api/models";

/** Who does a kind of work, with all there is to choose. Nothing in the demo, which asks no models,
 * and nothing until we know. */
export function useWork(kind: WorkKind) {
  const inDemo = useInDemo();
  const { data: choices } = useModelChoices({ enabled: !inDemo });
  if (inDemo || !choices) return null;
  return { choices, work: choices.work.find((work) => work.kind === kind)! };
}
