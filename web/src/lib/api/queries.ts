import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import type { JobFilters } from "@/lib/jobs";

import { getApi, type Job, type Me, type PreferencesInput, type ProfileInput } from "./client";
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

export const JOBS_PAGE_SIZE = 20;

/** Open jobs matching the filters, a page at a time. */
export function useJobs(filters: JobFilters) {
  return useInfiniteQuery({
    queryKey: ["jobs", filters],
    queryFn: ({ pageParam, signal }) =>
      call(
        getApi().GET("/jobs", {
          params: {
            query: {
              q: filters.q.trim() || undefined,
              country: filters.country,
              work_mode: filters.work_mode,
              employment_type: filters.employment_type,
              company: filters.company,
              language: filters.language,
              posted_within: filters.posted_within ?? undefined,
              limit: JOBS_PAGE_SIZE,
              offset: pageParam,
            },
          },
          signal,
        }),
      ),
    initialPageParam: 0,
    getNextPageParam: (last) => {
      const next = last.offset + last.items.length;
      return next < last.total ? next : undefined;
    },
    placeholderData: keepPreviousData,
  });
}

/** The choices each filter offers, with counts. */
export function useJobFilterOptions() {
  return useQuery({
    queryKey: ["jobs", "filters"],
    queryFn: () => call(getApi().GET("/jobs/filters")),
    staleTime: 5 * 60 * 1000,
  });
}

export function useJob(id: number) {
  return useQuery({
    queryKey: ["job", id],
    queryFn: () => call(getApi().GET("/jobs/{job_id}", { params: { path: { job_id: id } } })),
    enabled: Number.isInteger(id) && id > 0,
  });
}

/** Add a job from its link. The rest of its board comes along. */
export function useImportJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => call(getApi().POST("/jobs/import", { body: { url } })),
    onSuccess: (job: Job) => {
      queryClient.setQueryData(["job", job.id], job);
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}
