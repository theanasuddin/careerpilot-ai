import { cacheLife } from "next/cache";

import { publicEnv } from "@/lib/env";

import type { Schemas } from "./client";

export type Numbers = Schemas["NumbersOut"];

/** How many jobs are open and how many employers they come from, read again every hour. The
 * first page does without them when the API doesn't answer. */
export async function readNumbers(): Promise<Numbers | null> {
  "use cache";
  let numbers: Numbers | null = null;
  try {
    const response = await fetch(`${publicEnv().apiUrl}/numbers`, { signal: AbortSignal.timeout(10_000) });
    if (response.ok) numbers = (await response.json()) as Numbers;
  } catch {
    // It has just been deployed, or it's down.
  }
  cacheLife({ stale: 300, revalidate: numbers ? 3600 : 300, expire: 30 * 86_400 });
  return numbers?.open_jobs ? numbers : null;
}
