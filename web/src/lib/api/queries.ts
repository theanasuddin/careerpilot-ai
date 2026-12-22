import {
  keepPreviousData,
  skipToken,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import type { JobFilters } from "@/lib/jobs";
import type { ItemKind } from "@/lib/profile";

import {
  getApi,
  type DocumentDetail,
  type FullProfile,
  type Job,
  type JobPasteInput,
  type Me,
  type PreferencesInput,
  type ProfileInput,
  type ProfileItemInput,
  type ReviewedCv,
  type SpokenLanguage,
} from "./client";
import { call } from "./errors";

const meKey = ["me"] as const;
const profileKey = ["profile"] as const;
const replacementsKey = ["profile-replacements"] as const;
const documentsKey = ["documents"] as const;
const documentKey = (id: string) => ["document", id] as const;

/** The signed-in person's name, headline and preferences. The first call creates both. */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: () => call(getApi().GET("/me")),
  });
}

export function useSavePreferences() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PreferencesInput) => call(getApi().PUT("/me/preferences", { body })),
    onSuccess: (preferences) => {
      queryClient.setQueryData<Me>(meKey, (me) => (me ? { ...me, preferences } : me));
      // Companies to skip decide which jobs are listed.
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

// The profile

/** Everything on the profile: the basics plus jobs, studies, skills and languages. */
export function useProfile() {
  return useQuery({
    queryKey: profileKey,
    queryFn: () => call(getApi().GET("/profile")),
  });
}

/**
 * How many times a CV took the place of the profile since the app was opened. Forms that were
 * open on the profile page at that moment have to start again, so the page uses this as a key.
 */
export function useProfileReplacements(): number {
  const { data = 0 } = useQuery<number>({ queryKey: replacementsKey, queryFn: skipToken, gcTime: Infinity });
  return data;
}

function profileChanged(queryClient: QueryClient, profile: FullProfile) {
  queryClient.setQueryData(profileKey, profile);
  void queryClient.invalidateQueries({ queryKey: meKey });
  // Jobs show which of their skills are on the profile.
  void queryClient.invalidateQueries({ queryKey: ["jobs"] });
  void queryClient.invalidateQueries({ queryKey: ["job"] });
}

export function useSaveProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ProfileInput) => call(getApi().PUT("/me/profile", { body })),
    onSuccess: (profile) => {
      queryClient.setQueryData<Me>(meKey, (me) => (me ? { ...me, profile } : me));
      queryClient.setQueryData<FullProfile>(profileKey, (full) => (full ? { ...full, ...profile } : full));
    },
  });
}

/** Saves one list, such as all jobs, in the order given. */
export function useSaveItems(kind: ItemKind) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (items: ProfileItemInput[]) =>
      call(getApi().PUT("/profile/items/{kind}", { params: { path: { kind } }, body: { items } })),
    onSuccess: (profile) => profileChanged(queryClient, profile),
  });
}

export function useSaveSkills() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (skills: string[]) => call(getApi().PUT("/profile/skills", { body: { skills } })),
    onSuccess: (profile) => profileChanged(queryClient, profile),
  });
}

export function useSaveLanguages() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (languages: SpokenLanguage[]) =>
      call(getApi().PUT("/profile/languages", { body: { languages } })),
    onSuccess: (profile) => profileChanged(queryClient, profile),
  });
}

// CVs

const isUnderway = (status: string) => status === "reading" || status === "waiting";

export function useDocuments() {
  return useQuery({
    queryKey: documentsKey,
    queryFn: () => call(getApi().GET("/documents")),
    refetchInterval: ({ state }) =>
      state.data?.items.some((document) => isUnderway(document.status)) ? 10_000 : false,
  });
}

/** One CV with its text and draft. Checks back by itself while the CV is being read. */
export function useDocument(id: string) {
  return useQuery({
    queryKey: documentKey(id),
    queryFn: () => call(getApi().GET("/documents/{document_id}", { params: { path: { document_id: id } } })),
    refetchInterval: ({ state }) => {
      if (state.data?.status === "reading") return 3_000;
      return state.data?.status === "waiting" ? 20_000 : false;
    },
  });
}

function documentChanged(queryClient: QueryClient, document: DocumentDetail) {
  queryClient.setQueryData(documentKey(document.id), document);
  void queryClient.invalidateQueries({ queryKey: documentsKey });
}

export function useUploadDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) =>
      call(
        getApi().POST("/documents", {
          // The generated type calls a file a string.
          body: { file: file as unknown as string },
          bodySerializer: () => {
            const form = new FormData();
            form.append("file", file);
            return form;
          },
        }),
      ),
    onSuccess: (document) => documentChanged(queryClient, document),
  });
}

/** Has a CV read. Takes a few seconds, and up to a minute when the models are slow. */
export function useReadDocument(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (method: "model" | "rules") =>
      call(
        getApi().POST("/documents/{document_id}/read", {
          params: { path: { document_id: id } },
          body: { method },
        }),
      ),
    onMutate: () => {
      queryClient.setQueryData<DocumentDetail>(documentKey(id), (document) =>
        document ? { ...document, status: "reading" } : document,
      );
    },
    onSuccess: (document) => documentChanged(queryClient, document),
    onError: () => void queryClient.invalidateQueries({ queryKey: documentKey(id) }),
  });
}

/** Makes the checked draft the profile. */
export function useApplyDocument(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ReviewedCv) =>
      call(
        getApi().POST("/documents/{document_id}/apply", { params: { path: { document_id: id } }, body }),
      ),
    onSuccess: (profile) => {
      profileChanged(queryClient, profile);
      queryClient.setQueryData<number>(replacementsKey, (count = 0) => count + 1);
      void queryClient.invalidateQueries({ queryKey: documentsKey });
      void queryClient.invalidateQueries({ queryKey: documentKey(id) });
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(getApi().DELETE("/documents/{document_id}", { params: { path: { document_id: id } } })),
    onSuccess: async (_, id) => {
      queryClient.removeQueries({ queryKey: documentKey(id) });
      await queryClient.invalidateQueries({ queryKey: documentsKey });
    },
  });
}

/** Downloads the original file. The address works for one minute. */
export function useDownloadDocument() {
  return useMutation({
    mutationFn: (id: string) =>
      call(getApi().GET("/documents/{document_id}/file", { params: { path: { document_id: id } } })),
    onSuccess: ({ url }) => window.location.assign(url),
  });
}

// Jobs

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
              finnish: filters.finnish,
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

function jobAdded(queryClient: QueryClient, job: Job) {
  queryClient.setQueryData(["job", job.id], job);
  void queryClient.invalidateQueries({ queryKey: ["jobs"] });
}

/** Add a job from its link. The rest of its board comes along. */
export function useImportJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => call(getApi().POST("/jobs/import", { body: { url } })),
    onSuccess: (job) => jobAdded(queryClient, job),
  });
}

/** Add a job from the text of its ad. Only the person who adds it sees it. */
export function usePasteJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: JobPasteInput) => call(getApi().POST("/jobs/paste", { body })),
    onSuccess: (job) => jobAdded(queryClient, job),
  });
}

/** Delete an ad this person pasted in. */
export function useDeleteJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      call(getApi().DELETE("/jobs/{job_id}", { params: { path: { job_id: id } } })),
    onSuccess: (_, id) => {
      // The ad's own page is still open for a moment, and asking for it again would show an error.
      void queryClient.invalidateQueries({ queryKey: ["job", id], refetchType: "none" });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}
