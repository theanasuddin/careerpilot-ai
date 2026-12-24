import { useQuery } from "@tanstack/react-query";

import { getApi } from "./client";
import { call } from "./errors";
import { modelsKey, sharesKey } from "./keys";

/** What's left of today's shares. They go down all over the app, so it's never taken for fresh. */
export function useShares() {
  return useQuery({
    queryKey: sharesKey,
    queryFn: () => call(getApi().GET("/me/shares")),
    staleTime: 0,
  });
}

/** What the language models did for everyone, and which of them rest. */
export function useModels() {
  return useQuery({
    queryKey: modelsKey,
    queryFn: () => call(getApi().GET("/models")),
    staleTime: 0,
  });
}
