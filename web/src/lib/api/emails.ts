import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getApi, type EmailSettings, type EmailSettingsInput, type EmailSwitches } from "./client";
import { call } from "./errors";
import { emailSettingsKey, emailSwitchesKey } from "./keys";

export function useEmailSettings() {
  return useQuery({
    queryKey: emailSettingsKey,
    queryFn: () => call(getApi().GET("/emails/settings")),
  });
}

export function useSaveEmailSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: EmailSettingsInput) => call(getApi().PUT("/emails/settings", { body })),
    onSuccess: (saved) => queryClient.setQueryData<EmailSettings>(emailSettingsKey, saved),
  });
}

/** Sends today's email right away, to see that it arrives. */
export function useTryEmail() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => call(getApi().POST("/emails/try")),
    onSuccess: (settings) => queryClient.setQueryData<EmailSettings>(emailSettingsKey, settings),
  });
}

/** What the link in an email can switch off. It works without signing in. */
export function useEmailSwitches(token: string) {
  return useQuery({
    queryKey: emailSwitchesKey(token),
    queryFn: () => call(getApi().GET("/emails/off/{token}", { params: { path: { token } } })),
  });
}

export function useSaveEmailSwitches(token: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: EmailSwitches) =>
      call(getApi().PUT("/emails/off/{token}", { params: { path: { token } }, body })),
    onSuccess: (saved) => {
      queryClient.setQueryData<EmailSwitches>(emailSwitchesKey(token), saved);
      void queryClient.invalidateQueries({ queryKey: emailSettingsKey });
    },
  });
}
