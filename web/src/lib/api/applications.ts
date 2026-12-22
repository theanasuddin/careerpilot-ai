import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import type { OpenStage } from "@/lib/applications";

import {
  getApi,
  type Application,
  type ApplicationDetail,
  type ApplicationInput,
  type ApplicationList,
  type JobSummary,
} from "./client";
import { call } from "./errors";
import { applicationKey, applicationsKey } from "./keys";
import { boardChanged, markJob, saveJob } from "./queries";

/** Every job on the board. */
export function useApplications() {
  return useQuery({
    queryKey: applicationsKey,
    queryFn: () => call(getApi().GET("/applications")),
  });
}

/** One application with its history and notes. */
export function useApplication(id: string) {
  return useQuery({
    queryKey: applicationKey(id),
    queryFn: () => call(getApi().GET("/applications/{application_id}", { params: { path: { application_id: id } } })),
  });
}

function inList(queryClient: QueryClient, id: string, change: (application: Application) => Application) {
  queryClient.setQueryData<ApplicationList>(applicationsKey, (list) =>
    list ? { ...list, items: list.items.map((item) => (item.id === id ? change(item) : item)) } : list,
  );
}

/** Shows an application's new state on its page, on the board and wherever its job is listed. */
function applicationChanged(queryClient: QueryClient, application: ApplicationDetail) {
  queryClient.setQueryData(applicationKey(application.id), application);
  inList(queryClient, application.id, () => application);
  markJob(queryClient, application.job.id, () => ({ application: application.job.application }));
}

/** Move an application to another stage, or change its dates. Leave out what stays. */
export function useChangeApplication() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: ApplicationInput & { id: string }) =>
      call(getApi().PATCH("/applications/{application_id}", { params: { path: { application_id: id } }, body })),
    // A card lands in its new column before the API has answered.
    onMutate: async ({ id, stage, outcome = null }) => {
      if (!stage) return;
      await queryClient.cancelQueries({ queryKey: applicationsKey });
      const before = queryClient.getQueryData<ApplicationList>(applicationsKey)?.items.find((item) => item.id === id);
      inList(queryClient, id, (item) => ({ ...item, stage, outcome, moved_at: new Date().toISOString() }));
      return { before };
    },
    onError: (_, { id }, saved) => {
      if (saved?.before) inList(queryClient, id, () => saved.before!);
      void queryClient.invalidateQueries({ queryKey: applicationsKey });
    },
    onSuccess: (application) => applicationChanged(queryClient, application),
  });
}

/** Delete an application with its notes. The job stays in the lists. */
export function useRemoveApplication() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id }: Pick<Application, "id" | "job">) =>
      call(getApi().DELETE("/applications/{application_id}", { params: { path: { application_id: id } } })),
    onSuccess: (_, { id, job }) => {
      queryClient.setQueryData<ApplicationList>(applicationsKey, (list) =>
        list ? { ...list, items: list.items.filter((item) => item.id !== id) } : list,
      );
      boardChanged(queryClient, job.id, null);
      // Its page is still open for a moment, and asking for it again would show an error.
      void queryClient.invalidateQueries({ queryKey: applicationKey(id), refetchType: "none" });
    },
  });
}

/** Put a job that was just added straight on the board. */
export function useAddToBoard() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: saveJob,
    onSuccess: (application, jobId) => boardChanged(queryClient, jobId, application),
  });
}

/** Take a job to a stage from its own page, whether or not it's on the board yet. */
export function useMoveJob({ id, application }: Pick<JobSummary, "id" | "application">) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (stage: OpenStage) => {
      const { id: applicationId } = application ?? (await saveJob(id));
      return call(
        getApi().PATCH("/applications/{application_id}", {
          params: { path: { application_id: applicationId } },
          body: { stage },
        }),
      );
    },
    onSuccess: (moved) => {
      boardChanged(queryClient, id, moved.job.application);
      applicationChanged(queryClient, moved);
    },
  });
}

// Notes

export function useAddNote(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (text: string) =>
      call(
        getApi().POST("/applications/{application_id}/notes", {
          params: { path: { application_id: id } },
          body: { text },
        }),
      ),
    onSuccess: (application) => applicationChanged(queryClient, application),
  });
}

export function useEditNote(id: string, noteId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (text: string) =>
      call(
        getApi().PUT("/applications/{application_id}/notes/{note_id}", {
          params: { path: { application_id: id, note_id: noteId } },
          body: { text },
        }),
      ),
    onSuccess: (application) => applicationChanged(queryClient, application),
  });
}

export function useDeleteNote(id: string, noteId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      call(
        getApi().DELETE("/applications/{application_id}/notes/{note_id}", {
          params: { path: { application_id: id, note_id: noteId } },
        }),
      ),
    onSuccess: (application) => applicationChanged(queryClient, application),
  });
}
