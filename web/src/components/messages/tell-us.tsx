"use client";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";

import { useMessageDialog } from "./message-context";

/** On a page that broke. Whoever looks around the demo has no address to answer to. */
export function TellUs() {
  const { setOpen } = useMessageDialog();
  if (useInDemo()) return null;
  return (
    <Button variant="ghost" onClick={() => setOpen(true)}>
      Tell us what you did
    </Button>
  );
}
