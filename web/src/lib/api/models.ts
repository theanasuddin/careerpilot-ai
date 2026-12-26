import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { demoToken } from "@/lib/demo";

import { getApi, type ModelChoices, type WorkKind } from "./client";
import { call } from "./errors";
import { allTextsKey, creditKey, modelChoicesKey, offeredModelsKey } from "./keys";

/** Which model someone wants for what, and their account at OpenRouter. The demo asks no models. We look
 * at that just before we'd ask, because a page that has only come to life doesn't know where it is. */
export function useModelChoices() {
  return useQuery({
    queryKey: modelChoicesKey,
    queryFn: () => call(getApi().GET("/models/choices")),
    enabled: () => typeof document === "undefined" || demoToken() === null,
  });
}

/** Everything they could pick with an account. The prices are of today, not of this minute. */
export function useOfferedModels(enabled: boolean) {
  return useQuery({
    queryKey: offeredModelsKey,
    queryFn: () => call(getApi().GET("/models/offered")),
    staleTime: 30 * 60_000,
    enabled,
  });
}

/** What OpenRouter says about our key to their account. */
export function useCredit(enabled: boolean) {
  return useQuery({
    queryKey: creditKey,
    queryFn: () => call(getApi().GET("/models/account")),
    enabled,
  });
}

function useChange<Wanted>(change: (wanted: Wanted) => Promise<ModelChoices>) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "models" },
    mutationFn: change,
    onSuccess: (choices) => {
      queryClient.setQueryData<ModelChoices>(modelChoicesKey, choices);
      // A better model may be there now for a letter that has been written already.
      void queryClient.invalidateQueries({ queryKey: allTextsKey });
    },
  });
}

/** A model for one or more kinds of work. Without a name it's left to us again. */
export type Pick = { kinds: WorkKind[]; name: string | null; own?: boolean };

export function usePickModel() {
  return useChange(async ({ kinds, name, own = false }: Pick) => {
    let choices: ModelChoices | undefined;
    for (const kind of kinds) {
      choices = await call(getApi().PUT("/models/choices/{kind}", { params: { path: { kind } }, body: { name, own } }));
    }
    return choices!;
  });
}

/** With what OpenRouter sent back with them. */
export function useConnectAccount() {
  return useChange((body: { code: string; verifier: string }) => call(getApi().POST("/models/account", { body })));
}

export function useDisconnectAccount() {
  return useChange(() => call(getApi().DELETE("/models/account")));
}
