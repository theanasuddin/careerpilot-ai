import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getApi, type Me, type PreferencesInput, type ProfileInput } from "./client";
import { call } from "./errors";

export const meQueryKey = ["me"] as const;

/** The signed-in person's profile and preferences. The first call creates both. */
export function useMe() {
  return useQuery({
    queryKey: meQueryKey,
    queryFn: () => call(getApi().GET("/me")),
  });
}

export function useSaveProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ProfileInput) => call(getApi().PUT("/me/profile", { body })),
    onSuccess: (profile) => {
      queryClient.setQueryData<Me>(meQueryKey, (me) => (me ? { ...me, profile } : me));
    },
  });
}

export function useSavePreferences() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PreferencesInput) => call(getApi().PUT("/me/preferences", { body })),
    onSuccess: (preferences) => {
      queryClient.setQueryData<Me>(meQueryKey, (me) => (me ? { ...me, preferences } : me));
    },
  });
}
