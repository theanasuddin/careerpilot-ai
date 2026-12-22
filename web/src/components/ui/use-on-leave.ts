"use client";

import { useEffectEvent, useLayoutEffect } from "react";

/**
 * Runs `tidyUp` when someone leaves the page this component is on.
 *
 * Next keeps the last few pages mounted but hidden, and shows them again as they were. Text in
 * a form should survive that. An open dialog or the result of an upload shouldn't.
 */
export function useOnLeave(tidyUp: () => void): void {
  const leave = useEffectEvent(tidyUp);
  useLayoutEffect(() => () => leave(), []);
}
