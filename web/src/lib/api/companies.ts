import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getApi } from "./client";
import { call } from "./errors";
import { companiesKey, jobsKey, sharesKey } from "./keys";

/** Every employer whose job board we read. */
export function useCompanies() {
  return useQuery({
    queryKey: companiesKey,
    queryFn: () => call(getApi().GET("/companies")),
  });
}

/** Asks the job boards for an employer, by its name or an address. Nothing changes by it. */
export function useLookForEmployer() {
  return useMutation({
    mutationFn: (what: string) => call(getApi().POST("/companies/look", { body: { what } })),
  });
}

export function useAddEmployer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => call(getApi().POST("/companies", { body: { url } })),
    onSuccess: () => {
      // Its jobs are in every list and in every number by now.
      void queryClient.invalidateQueries({ queryKey: jobsKey });
      void queryClient.invalidateQueries({ queryKey: sharesKey });
    },
  });
}
