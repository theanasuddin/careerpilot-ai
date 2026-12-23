import { useClientValue } from "@/components/ui/use-client-value";
import { demoToken } from "@/lib/demo";

const inDemo = () => demoToken() !== null;

/** Whether someone looks around in the demo. For what only CSS has to know, there's the `demo:`
 * variant. */
export function useInDemo(): boolean {
  return useClientValue(inDemo, false);
}
