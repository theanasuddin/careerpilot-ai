import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { withoutQuestion, withQuestion } from "@/lib/interviews";

import { applicationChanged } from "./applications";
import {
  getApi,
  type ApplicationDetail,
  type InterviewInput,
  type InterviewQuestion,
  type InterviewQuestionChange,
  type InterviewQuestionInput,
  type Preparation,
  type TryInput,
} from "./client";
import { ApiError, call } from "./errors";
import { download } from "./files";
import { applicationKey, applicationsKey, preparationKey, sharesKey } from "./keys";

// When and where

/** Reads an invitation. Nothing of it is kept. */
export function useReadInvitation() {
  return useMutation({
    mutationFn: (text: string) => call(getApi().POST("/interviews/read", { body: { text } })),
  });
}

/** The questions stand in the order that fits the next interview. */
function interviewsChanged(queryClient: QueryClient, application: ApplicationDetail) {
  applicationChanged(queryClient, application);
  void queryClient.invalidateQueries({ queryKey: preparationKey(application.id) });
}

/** Add an interview, or change the one with this ID. */
export function useSaveInterview(applicationId: string, id: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: InterviewInput) =>
      call(
        id
          ? getApi().PUT("/interviews/{interview_id}", { params: { path: { interview_id: id } }, body })
          : getApi().POST("/applications/{application_id}/interviews", {
              params: { path: { application_id: applicationId } },
              body,
            }),
      ),
    onSuccess: (application) => interviewsChanged(queryClient, application),
  });
}

export function useRemoveInterview() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(getApi().DELETE("/interviews/{interview_id}", { params: { path: { interview_id: id } } })),
    onSuccess: (application) => interviewsChanged(queryClient, application),
  });
}

/** A file that every calendar can open. */
export function useCalendarFile() {
  return useMutation({
    mutationFn: (id: string) =>
      download(
        getApi().GET("/interviews/{interview_id}/calendar", {
          params: { path: { interview_id: id } },
          parseAs: "blob",
        }),
      ),
  });
}

// The preparation

export function usePreparation(applicationId: string) {
  return useQuery({
    queryKey: preparationKey(applicationId),
    queryFn: () =>
      call(
        getApi().GET("/applications/{application_id}/preparation", {
          params: { path: { application_id: applicationId } },
        }),
      ),
    refetchInterval: ({ state }) => (state.data?.status === "writing" ? 2_000 : false),
  });
}

function preparationChanged(
  queryClient: QueryClient,
  applicationId: string,
  change: (preparation: Preparation) => Preparation,
) {
  queryClient.setQueryData<Preparation>(preparationKey(applicationId), (found) => (found ? change(found) : found));
}

/** On the board, a card says so once someone has begun with an application. */
function begun(queryClient: QueryClient, applicationId: string) {
  void queryClient.invalidateQueries({ queryKey: applicationKey(applicationId) });
  void queryClient.invalidateQueries({ queryKey: applicationsKey });
}

/** Put the questions together, or once more. What someone has done something with stays. */
export function usePrepare(applicationId: string) {
  const queryClient = useQueryClient();
  const params = { path: { application_id: applicationId } };
  return useMutation({
    mutationFn: async () => {
      try {
        return await call(getApi().POST("/applications/{application_id}/preparation", { params }));
      } catch (error) {
        // They're on their way already, in another tab or behind the scenes.
        if (error instanceof ApiError && error.code === "still_writing") {
          return call(getApi().GET("/applications/{application_id}/preparation", { params }));
        }
        throw error;
      }
    },
    onSuccess: (preparation) => {
      queryClient.setQueryData(preparationKey(applicationId), preparation);
      begun(queryClient, applicationId);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: sharesKey }),
  });
}

/** What to get across, in one's own words. Null brings back what we chose. */
export function useSavePoints(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (points: string[] | null) =>
      call(
        getApi().PATCH("/applications/{application_id}/preparation", {
          params: { path: { application_id: applicationId } },
          body: { points },
        }),
      ),
    onSuccess: (preparation) => queryClient.setQueryData(preparationKey(applicationId), preparation),
  });
}

/** The page for the day, in the design of the CV. */
export function useDownloadDay(applicationId: string) {
  return useMutation({
    mutationFn: () =>
      download(
        getApi().GET("/applications/{application_id}/preparation/pdf", {
          params: { path: { application_id: applicationId } },
          parseAs: "blob",
        }),
      ),
  });
}

/** That page, and behind it the letter, the CV and the documents to take along, in one PDF. */
export function useDownloadPapers(applicationId: string) {
  return useMutation({
    mutationFn: () =>
      download(
        getApi().GET("/applications/{application_id}/preparation/papers", {
          params: { path: { application_id: applicationId } },
          parseAs: "blob",
        }),
      ),
  });
}

// One question

export function useAddInterviewQuestion(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: InterviewQuestionInput) =>
      call(
        getApi().POST("/applications/{application_id}/preparation/questions", {
          params: { path: { application_id: applicationId } },
          body,
        }),
      ),
    onSuccess: (question) => {
      preparationChanged(queryClient, applicationId, (found) => withQuestion(found, question));
      begun(queryClient, applicationId);
    },
  });
}

/** Only what's in the change changes. A press shows at once, and goes back when it didn't work.
 * Changes to one question go out one after the other, so the last one wins. */
export function useChangeInterviewQuestion(applicationId: string, { id }: Pick<InterviewQuestion, "id">) {
  const queryClient = useQueryClient();
  const mutationKey = ["interview-question", id];
  const put = (question: InterviewQuestion) =>
    preparationChanged(queryClient, applicationId, (found) => withQuestion(found, question));
  const find = () => {
    const found = queryClient.getQueryData<Preparation>(preparationKey(applicationId));
    return [...(found?.questions ?? []), ...(found?.for_them ?? [])].find((question) => question.id === id);
  };
  return useMutation({
    mutationKey,
    scope: { id: `interview-question-${id}` },
    mutationFn: (body: InterviewQuestionChange) =>
      call(getApi().PATCH("/interviews/questions/{question_id}", { params: { path: { question_id: id } }, body })),
    onMutate: ({ ready, chosen, asked }) => {
      const before = find();
      if (!before) return;
      put({
        ...before,
        ready: ready ?? before.ready,
        chosen: chosen ?? before.chosen,
        asked: asked ?? before.asked,
      });
      return { before };
    },
    onError: (_, __, saved) => {
      if (saved?.before) put(saved.before);
    },
    onSuccess: (question) => {
      // With another change on its way, this answer is old already.
      if (queryClient.isMutating({ mutationKey }) === 1) put(question);
    },
  });
}

export function useRemoveInterviewQuestion(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(getApi().DELETE("/interviews/questions/{question_id}", { params: { path: { question_id: id } } })),
    onSuccess: (_, id) => preparationChanged(queryClient, applicationId, (found) => withoutQuestion(found, id)),
  });
}

/** One way to say it, from what the profile has. Nothing of it is kept. */
export function useOneWayToSayIt(questionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      call(
        getApi().POST("/interviews/questions/{question_id}/example", {
          params: { path: { question_id: questionId } },
        }),
      ),
    onSettled: () => queryClient.invalidateQueries({ queryKey: sharesKey }),
  });
}

// Practice

/** What someone said in a recording. It isn't kept. */
export function useHear(questionId: string) {
  return useMutation({
    mutationFn: ({ recording, language }: { recording: Blob; language: string }) =>
      call(
        getApi().POST("/interviews/questions/{question_id}/heard", {
          params: { path: { question_id: questionId } },
          // The generated type calls a file a string.
          body: { recording: recording as unknown as string, language },
          bodySerializer: () => {
            const form = new FormData();
            form.append("recording", recording, "answer");
            form.append("language", language);
            return form;
          },
        }),
      ),
  });
}

/** Hand in an answer, and hear what to make of it. */
export function usePractise(applicationId: string, question: InterviewQuestion) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: TryInput) =>
      call(
        getApi().POST("/interviews/questions/{question_id}/tries", {
          params: { path: { question_id: question.id } },
          body,
        }),
      ),
    onSuccess: (done) =>
      preparationChanged(queryClient, applicationId, (found) => {
        const now = found.questions.find(({ id }) => id === question.id) ?? question;
        return {
          ...withQuestion(found, { ...now, tries: [...now.tries, done] }),
          practice_left: Math.max(0, found.practice_left - 1),
        };
      }),
  });
}

export function useForgetTry(applicationId: string, question: InterviewQuestion) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(getApi().DELETE("/interviews/tries/{try_id}", { params: { path: { try_id: id } } })),
    onSuccess: (_, id) =>
      preparationChanged(queryClient, applicationId, (found) => {
        const now = found.questions.find((each) => each.id === question.id) ?? question;
        return withQuestion(found, { ...now, tries: now.tries.filter((each) => each.id !== id) });
      }),
  });
}
