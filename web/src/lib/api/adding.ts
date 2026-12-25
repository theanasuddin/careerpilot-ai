import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { filesProblem, isPicture, isSavedLink, type Given } from "@/lib/adding";
import { inStrips } from "@/lib/pictures";

import { getApi, type Job, type JobFactsInput, type JobInput, type Look } from "./client";
import { ApiError, call } from "./errors";
import { applicationPagesKey, applicationsKey, jobKey, jobsKey } from "./keys";

/** Has a link opened, or an ad read. It says what's in it, or why there's nothing to be had. */
export function useLook() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: look,
    onSuccess: ({ ad, job }) => {
      // One that came in with its employer's job board, and the board's other jobs with it.
      if (job && !ad) void queryClient.invalidateQueries({ queryKey: jobsKey });
    },
  });
}

async function look(given: Given): Promise<Look> {
  switch (given.kind) {
    case "text":
      return call(
        getApi().POST("/jobs/look", {
          body: { text: given.text, html: given.html || null, listed_on: given.listedOn },
        }),
      );
    case "page":
      return call(getApi().POST("/jobs/look/page", { body: { url: given.url, html: given.html } }));
    case "files": {
      const problem = filesProblem(given.files);
      if (problem) throw new ApiError(0, "files", problem);
      const [first] = given.files;
      if (isSavedLink(first)) return look({ kind: "text", text: await first.text() });
      const files = given.files.every(isPicture) ? await inStrips(given.files) : given.files;
      return call(
        getApi().POST("/jobs/look/files", {
          // The generated type calls a file a string.
          body: { files: files as unknown as string[] },
          bodySerializer: () => {
            const form = new FormData();
            for (const file of files) form.append("files", file);
            return form;
          },
        }),
      );
    }
  }
}

/** Add a job. Only the person who adds it sees it. */
export function useAddJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: JobInput) => call(getApi().POST("/jobs", { body })),
    onSuccess: (job) => jobStored(queryClient, job),
  });
}

/** Correct what a job of one's own says about itself. */
export function useCorrectJob(id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: JobFactsInput) =>
      call(getApi().PUT("/jobs/{job_id}", { params: { path: { job_id: id } }, body })),
    onSuccess: (job) => {
      jobStored(queryClient, job);
      // The board has its title and its last day.
      void queryClient.invalidateQueries({ queryKey: applicationsKey });
      void queryClient.invalidateQueries({ queryKey: applicationPagesKey });
    },
  });
}

/** Delete an ad this person added. */
export function useDeleteJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => call(getApi().DELETE("/jobs/{job_id}", { params: { path: { job_id: id } } })),
    onSuccess: (_, id) => {
      // The ad's own page is still open for a moment, and asking for it again would show an error.
      void queryClient.invalidateQueries({ queryKey: jobKey(id), refetchType: "none" });
      void queryClient.invalidateQueries({ queryKey: jobsKey });
    },
  });
}

function jobStored(queryClient: QueryClient, job: Job) {
  queryClient.setQueryData(jobKey(job.id), job);
  void queryClient.invalidateQueries({ queryKey: jobsKey });
}
