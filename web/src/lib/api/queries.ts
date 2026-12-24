import {
  keepPreviousData,
  skipToken,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
  type QueryClient,
} from "@tanstack/react-query";

import { stillListed, type JobFilters, type Places } from "@/lib/jobs";
import type { Rating } from "@/lib/match";
import type { ItemKind } from "@/lib/profile";

import {
  getApi,
  type ApplicationRef,
  type BestMatches,
  type Chat,
  type DesignPage,
  type DocumentDetail,
  type FeedbackInput,
  type FullProfile,
  type Job,
  type JobList,
  type JobPasteInput,
  type JobSummary,
  type Me,
  type NotedJob,
  type Picks,
  type PreferencesInput,
  type ProfileInput,
  type ProfileItemInput,
  type Ratings,
  type ReviewedCv,
  type ScoringInput,
  type OwnSectionInput,
  type SpokenLanguage,
} from "./client";
import { call } from "./errors";
import {
  allTextsKey,
  applicationsKey,
  bestMatchesKey,
  chatsKey,
  cvsKey,
  designKey,
  documentKey,
  documentsKey,
  insightsKey,
  jobFiltersKey,
  jobKey,
  jobListKey,
  jobPagesKey,
  jobsKey,
  meKey,
  nextRoundKey,
  nudgesKey,
  picksKey,
  profileKey,
  ratingReportKey,
  ratingsKey,
  replacementsKey,
} from "./keys";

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
      scoresChanged(queryClient);
    },
  });
}

/** How much each part of the score counts, and what limits it. */
export function useSaveScoring() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ScoringInput) => call(getApi().PUT("/me/scoring", { body })),
    onSuccess: (scoring) => {
      queryClient.setQueryData<Me>(meKey, (me) => (me ? { ...me, scoring } : me));
      scoresChanged(queryClient);
    },
  });
}

/** The API scores every job again when it's next asked, so everything with a score is old. */
export function scoresChanged(queryClient: QueryClient) {
  // An answer from before the first score says to upload a CV. It mustn't come up again
  // while the next one is on its way.
  void queryClient.resetQueries({
    queryKey: bestMatchesKey,
    predicate: ({ state }) => !(state.data as BestMatches | undefined)?.scored,
  });
  void queryClient.invalidateQueries({ queryKey: jobsKey });
  void queryClient.invalidateQueries({ queryKey: jobPagesKey });
  void queryClient.invalidateQueries({ queryKey: ratingReportKey });
  // One may be about an employer whose jobs they don't want to see any more.
  void queryClient.invalidateQueries({ queryKey: nudgesKey });
}

/** What the jobs within reach ask for, and how far applications got. */
export function useInsights() {
  return useQuery({
    queryKey: insightsKey,
    queryFn: () => call(getApi().GET("/insights")),
    // Nearly everything someone does elsewhere changes a number here.
    staleTime: 0,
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

export function profileChanged(queryClient: QueryClient, profile: FullProfile) {
  queryClient.setQueryData(profileKey, profile);
  void queryClient.invalidateQueries({ queryKey: meKey });
  scoresChanged(queryClient);
  papersChanged(queryClient);
}

/** CVs say what's on the profile, the design page lists it, and letters are checked against it. */
function papersChanged(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: cvsKey });
  void queryClient.invalidateQueries({ queryKey: designKey });
  void queryClient.invalidateQueries({ queryKey: allTextsKey });
}

export function useSaveProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ProfileInput) => call(getApi().PUT("/me/profile", { body })),
    onSuccess: (profile) => {
      queryClient.setQueryData<Me>(meKey, (me) => (me ? { ...me, profile } : me));
      queryClient.setQueryData<FullProfile>(profileKey, (full) => (full ? { ...full, ...profile } : full));
      // Where someone lives and what they call themselves count in the scores.
      scoresChanged(queryClient);
      papersChanged(queryClient);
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

/** What has a heading of their own. It's on their CVs, and counts in no score. */
export function useSaveOwnSections() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sections: OwnSectionInput[]) => call(getApi().PUT("/profile/sections", { body: { sections } })),
    onSuccess: (profile) => {
      queryClient.setQueryData(profileKey, profile);
      papersChanged(queryClient);
    },
  });
}

/**
 * Keep a job, a project or a section of their own off their CV, or put it on it again. It stays on
 * the profile, and no score depends on it.
 */
export function useKeepOffCv() {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "kept-off" },
    mutationFn: ({ key, off }: { key: string; off: boolean }) =>
      call(getApi().PUT("/profile/cv/entries/{key}", { params: { path: { key } }, body: { left_out: off } })),
    // On the design page the tick changes at once.
    onMutate: ({ key, off }) => {
      queryClient.setQueryData<DesignPage>(designKey, (page) =>
        page
          ? { ...page, pieces: page.pieces.map((piece) => (piece.key === key ? { ...piece, on_cv: !off } : piece)) }
          : page,
      );
    },
    onSuccess: (profile) => {
      queryClient.setQueryData(profileKey, profile);
      void queryClient.invalidateQueries({ queryKey: cvsKey });
    },
    onError: () => void queryClient.invalidateQueries({ queryKey: designKey }),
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
    queryKey: [...jobListKey, filters],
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
              kind: filters.kind,
              fit: filters.fit,
              feedback: filters.feedback,
              skill: filters.skill,
              within_reach: filters.within_reach || undefined,
              posted_within: filters.posted_within ?? undefined,
              new_since: filters.new_since ?? undefined,
              places: filters.places ?? undefined,
              sort: filters.sort ?? undefined,
              limit: JOBS_PAGE_SIZE,
              offset: pageParam,
            },
          },
          signal,
        }),
      ),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      if (!last.items.length) return undefined;
      // Jobs that have left the API's list since then make its next page start earlier.
      const listed = pages.flatMap((page) => page.items).filter((job) => stillListed(job, filters)).length;
      return listed < last.total ? listed : undefined;
    },
    placeholderData: keepPreviousData,
  });
}

/** The choices each filter offers, with counts. */
export function useJobFilterOptions(places: Places | null) {
  return useQuery({
    queryKey: [...jobFiltersKey, places],
    queryFn: () => call(getApi().GET("/jobs/filters", { params: { query: { places: places ?? undefined } } })),
    staleTime: 5 * 60 * 1000,
    placeholderData: keepPreviousData,
  });
}

/** The few best jobs that someone hasn't said anything about yet. */
export function useBestMatches() {
  return useQuery({
    queryKey: bestMatchesKey,
    queryFn: () => call(getApi().GET("/matches/best")),
  });
}

/** What the scout picked in the last day. Null when it hasn't been round yet. */
export function usePicks({ every = false }: { every?: number | false } = {}) {
  return useQuery({
    queryKey: picksKey,
    queryFn: async ({ client }) => {
      const picks = await call(getApi().GET("/agent/picks"));
      const before = client.getQueryData<Picks | null>(picksKey);
      // The best matches leave out what's picked, so they're out of date now.
      if (before !== undefined && picks?.chat_id !== before?.chat_id) {
        void client.invalidateQueries({ queryKey: bestMatchesKey });
      }
      return picks;
    },
    refetchInterval: every,
  });
}

/** When it goes round for them next. `at` is null when that's now. */
export function useNextRound() {
  return useQuery({
    queryKey: nextRoundKey,
    queryFn: () => call(getApi().GET("/agent/next-round")),
    // When every model is busy it can become later.
    refetchInterval: 30_000,
  });
}

export function useJob(id: number) {
  return useQuery({
    queryKey: jobKey(id),
    queryFn: () => call(getApi().GET("/jobs/{job_id}", { params: { path: { job_id: id } } })),
    enabled: Number.isInteger(id) && id > 0,
  });
}

function jobAdded(queryClient: QueryClient, job: Job) {
  queryClient.setQueryData(jobKey(job.id), job);
  void queryClient.invalidateQueries({ queryKey: jobsKey });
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
      void queryClient.invalidateQueries({ queryKey: jobKey(id), refetchType: "none" });
      void queryClient.invalidateQueries({ queryKey: jobsKey });
    },
  });
}

// Matches

/**
 * Changes a job wherever it's shown: in lists, on its own page, among today's picks and in the
 * agent's answers. Lists keep a job that no longer belongs there until they're next opened, so
 * that a slip of the finger can be taken back.
 */
export function markJob(queryClient: QueryClient, id: number, change: (job: JobSummary) => Partial<Job>) {
  const mark = <T extends JobSummary>(job: T): T => (job.id === id ? { ...job, ...change(job) } : job);
  const markNoted = <T extends NotedJob>(jobs: T[]): T[] =>
    jobs.map((noted) => ({ ...noted, job: mark(noted.job) }));
  queryClient.setQueryData<Job>(jobKey(id), (job) => (job ? mark(job) : job));
  queryClient.setQueriesData<InfiniteData<JobList>>({ queryKey: jobListKey }, (list) =>
    list
      ? { ...list, pages: list.pages.map((page) => ({ ...page, items: page.items.map(mark) })) }
      : list,
  );
  queryClient.setQueryData<BestMatches>(bestMatchesKey, (best) =>
    best ? { ...best, items: best.items.map(mark) } : best,
  );
  queryClient.setQueryData<Picks | null>(picksKey, (picks) =>
    picks ? { ...picks, jobs: markNoted(picks.jobs) } : picks,
  );
  queryClient.setQueriesData<Chat>({ queryKey: chatsKey }, (chat) =>
    chat
      ? {
          ...chat,
          runs: chat.runs.map(({ answer, ...run }) => ({
            ...run,
            answer: answer && { ...answer, jobs: markNoted(answer.jobs) },
          })),
        }
      : chat,
  );
  void queryClient.invalidateQueries({ queryKey: jobsKey, refetchType: "none" });
}

/** Call a job a good match, turn it down, or take that back with null. */
export function useFeedback(id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (feedback: FeedbackInput | null) => {
      const params = { path: { job_id: id } };
      if (feedback) return call(getApi().PUT("/jobs/{job_id}/feedback", { params, body: feedback }));
      await call(getApi().DELETE("/jobs/{job_id}/feedback", { params }));
      return null;
    },
    onSuccess: (feedback) => {
      markJob(queryClient, id, ({ application }) => ({
        feedback: feedback?.verdict ?? null,
        feedback_reasons: feedback?.reasons ?? [],
        // The API takes a job that isn't for them off the board too, if it was only saved.
        application: feedback?.verdict === "bad" && !application?.started ? null : application,
      }));
      void queryClient.invalidateQueries({ queryKey: nudgesKey });
    },
  });
}

/** Puts a job on the board, as an application that hasn't been sent. */
export const saveJob = (id: number) =>
  call(getApi().PUT("/jobs/{job_id}/saved", { params: { path: { job_id: id } } }));

/** Shows that a job is on the board now, or that it's off it. */
export function boardChanged(queryClient: QueryClient, id: number, application: ApplicationRef | null) {
  markJob(queryClient, id, ({ feedback }) => ({
    application,
    // Someone who saves a job they had turned down has changed their mind.
    feedback: application && feedback === "bad" ? null : feedback,
  }));
  void queryClient.invalidateQueries({ queryKey: applicationsKey });
}

/** Put a job on the board, or take it off again. */
export function useSaveJob(id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (save: boolean) => {
      if (save) return saveJob(id);
      await call(getApi().DELETE("/jobs/{job_id}/saved", { params: { path: { job_id: id } } }));
      return null;
    },
    onSuccess: (application) => boardChanged(queryClient, id, application),
  });
}

/** Have a model put a match in words. Takes a few seconds. */
export function useExplainMatch(id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => call(getApi().POST("/jobs/{job_id}/explanation", { params: { path: { job_id: id } } })),
    onSuccess: (explanation) =>
      queryClient.setQueryData<Job>(jobKey(id), (job) => (job ? { ...job, explanation } : job)),
  });
}

// Rating jobs by hand

export function useRatings() {
  return useQuery({
    queryKey: ratingsKey,
    queryFn: () => call(getApi().GET("/ratings")),
  });
}

/** Choose the jobs to rate. Ratings from before are dropped. */
export function useStartRating() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => call(getApi().POST("/ratings")),
    onSuccess: (ratings) => {
      queryClient.setQueryData(ratingsKey, ratings);
      queryClient.removeQueries({ queryKey: ratingReportKey });
    },
  });
}

export function useRateJob() {
  const queryClient = useQueryClient();
  const put = (id: number, rating: Rating | null) =>
    queryClient.setQueryData<Ratings>(ratingsKey, (ratings) =>
      ratings
        ? { ...ratings, jobs: ratings.jobs.map((job) => (job.job_id === id ? { ...job, rating } : job)) }
        : ratings,
    );
  return useMutation({
    mutationFn: ({ id, rating }: { id: number; rating: Rating | null }) =>
      call(getApi().PUT("/ratings/{job_id}", { params: { path: { job_id: id } }, body: { rating } })),
    // The next job is on screen before the API has answered.
    onMutate: ({ id, rating }) => {
      const before = queryClient
        .getQueryData<Ratings>(ratingsKey)
        ?.jobs.find((job) => job.job_id === id)?.rating;
      put(id, rating);
      return { before: before ?? null };
    },
    onError: (_, { id }, saved) => put(id, saved?.before ?? null),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ratingReportKey }),
  });
}

/** How well the scores agree with someone's ratings. Null while there are too few. */
export function useRatingReport(enabled: boolean) {
  return useQuery({
    queryKey: ratingReportKey,
    queryFn: () => call(getApi().GET("/ratings/report")),
    enabled,
    staleTime: 5 * 60 * 1000,
  });
}
