import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { fileName, saveFile, type FileFormat } from "@/lib/save-file";

import { getApi, type CvChange, type CvForJob, type CvWording } from "./client";
import { call } from "./errors";
import { follow, isFollowed } from "./follow";
import { applicationKey, applicationsKey, cvKey, cvLengthKey, designPreviewsKey } from "./keys";

const pathOf = (applicationId: string) => ({ path: { application_id: applicationId } });
/** One CV is written at a time for each application. */
const workOn = (applicationId: string) => `cv-${applicationId}`;

/** The CV for one job, with the changes that wait for a yes or no. */
export function useCv(applicationId: string) {
  return useQuery({
    queryKey: cvKey(applicationId),
    queryFn: () => call(getApi().GET("/applications/{application_id}/cv", { params: pathOf(applicationId) })),
    refetchInterval: ({ state }) =>
      state.data?.status === "writing" && !isFollowed(workOn(applicationId)) ? 2_000 : false,
  });
}

/** How many pages the finished CV takes. It has to be set in type for that, so it comes a little later. */
export function useCvLength(applicationId: string, finished: boolean) {
  return useQuery({
    queryKey: cvLengthKey(applicationId),
    queryFn: () => call(getApi().GET("/applications/{application_id}/cv/length", { params: pathOf(applicationId) })),
    enabled: finished,
  });
}

/** It looks different on paper now. A CV that's ready shows in the application's history and on
 * the board too. */
function cvChanged(queryClient: QueryClient, applicationId: string) {
  void queryClient.invalidateQueries({ queryKey: cvLengthKey(applicationId) });
  void queryClient.invalidateQueries({ queryKey: designPreviewsKey });
  void queryClient.invalidateQueries({ queryKey: applicationKey(applicationId) });
  void queryClient.invalidateQueries({ queryKey: applicationsKey });
}

/** Look for what to change. Done as soon as the work has begun, and the steps come in after. */
export function useSuggestCv(applicationId: string) {
  const queryClient = useQueryClient();
  const again = () => void queryClient.invalidateQueries({ queryKey: cvKey(applicationId) });
  return useMutation({
    mutationFn: () =>
      follow<CvForJob>(
        call<ReadableStream | null>(
          getApi().POST("/applications/{application_id}/cv", { params: pathOf(applicationId), parseAs: "stream" }),
        ),
        {
          idOf: () => workOn(applicationId),
          onState: (cv) => queryClient.setQueryData(cvKey(applicationId), cv),
          // A stream that broke off isn't the end of the work.
          onEnd: () => {
            again();
            cvChanged(queryClient, applicationId);
          },
        },
      ),
    onError: again,
  });
}

/** Something the person says about the CV. One after the other, so the last answer is the
 * newest state. */
function useChangingCv<Said>(applicationId: string, say: (said: Said) => Promise<CvForJob>) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: workOn(applicationId) },
    mutationFn: say,
    onSuccess: (cv) => {
      queryClient.setQueryData(cvKey(applicationId), cv);
      cvChanged(queryClient, applicationId);
    },
    // Another tab may have changed it, or the profile.
    onError: () => void queryClient.invalidateQueries({ queryKey: cvKey(applicationId) }),
  });
}

export function useDecideOnChange(applicationId: string) {
  return useChangingCv(applicationId, ({ id, state }: Pick<CvChange, "id" | "state">) =>
    call(
      getApi().PUT("/applications/{application_id}/cv/changes/{change_id}", {
        params: { path: { application_id: applicationId, change_id: id } },
        body: { state },
      }),
    ),
  );
}

export function useAcceptAllChanges(applicationId: string) {
  return useChangingCv(applicationId, () =>
    call(getApi().POST("/applications/{application_id}/cv/accept", { params: pathOf(applicationId) })),
  );
}

/** A headline, a summary or a line in their own words. */
export function useWriteByHand(applicationId: string) {
  return useChangingCv(applicationId, (body: CvWording) =>
    call(getApi().PUT("/applications/{application_id}/cv/wording", { params: pathOf(applicationId), body })),
  );
}

/** Do without a job, a project or a degree on this CV, or put it back. */
export function useLeaveOut(applicationId: string) {
  return useChangingCv(applicationId, ({ key, leftOut }: { key: string; leftOut: boolean }) =>
    call(
      getApi().PUT("/applications/{application_id}/cv/entries/{key}", {
        params: { path: { application_id: applicationId, key } },
        body: { left_out: leftOut },
      }),
    ),
  );
}

export function useStartCvOver(applicationId: string) {
  return useChangingCv(applicationId, () =>
    call(getApi().DELETE("/applications/{application_id}/cv", { params: pathOf(applicationId) })),
  );
}

/** Saves a CV as a file: the one for a job, or their profile when there's no job. */
export function useDownloadCv(applicationId: string | null, name: string) {
  return useMutation({
    mutationFn: async (format: FileFormat) => {
      const file = await (applicationId === null
        ? call(getApi().GET("/profile/cv/{format}", { params: { path: { format } }, parseAs: "blob" }))
        : call(
            getApi().GET("/applications/{application_id}/cv/{format}", {
              params: { path: { application_id: applicationId, format } },
              parseAs: "blob",
            }),
          ));
      saveFile(file as Blob, fileName(name, format));
    },
  });
}
