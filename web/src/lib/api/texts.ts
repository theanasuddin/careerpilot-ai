import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import {
  getApi,
  type LetterInput,
  type QuestionInput,
  type SentenceDecision,
  type WrittenText,
  type WrittenTexts,
} from "./client";
import { call } from "./errors";
import { download, type FileFormat } from "./files";
import { follow, isFollowed } from "./follow";
import { applicationKey, applicationsKey, designPreviewsKey, previousTextKey, textsKey } from "./keys";

/** The letter and the answers of an application, with what the checks make of them now. */
export function useTexts(applicationId: string) {
  return useQuery({
    queryKey: textsKey(applicationId),
    queryFn: () =>
      call(getApi().GET("/applications/{application_id}/texts", { params: { path: { application_id: applicationId } } })),
    refetchInterval: ({ state }) => {
      const texts = state.data ? [state.data.letter, ...state.data.answers] : [];
      return texts.some((text) => text?.status === "writing" && !isFollowed(text.id)) ? 2_000 : false;
    },
  });
}

/** The version before this one, with what the checks make of it. */
export function usePreviousText(id: string) {
  return useQuery({
    queryKey: previousTextKey(id),
    queryFn: () => call(getApi().GET("/texts/{text_id}/previous", { params: { path: { text_id: id } } })),
  });
}

/** Put a text where it was, or a new question after the others. A letter looks different on paper
 * now, too. */
function textChanged(queryClient: QueryClient, applicationId: string, text: WrittenText) {
  void queryClient.invalidateQueries({ queryKey: previousTextKey(text.id) });
  if (text.kind === "letter") void queryClient.invalidateQueries({ queryKey: designPreviewsKey });
  queryClient.setQueryData<WrittenTexts>(textsKey(applicationId), (texts) => {
    if (!texts) return texts;
    if (text.kind === "letter") {
      // Who wrote the other version has nothing to do with this one.
      const sameWriter = texts.letter?.made_by === text.made_by;
      return { ...texts, letter: text, better_writer: texts.better_writer && sameWriter };
    }
    const known = texts.answers.some(({ id }) => id === text.id);
    return {
      ...texts,
      answers: known ? texts.answers.map((answer) => (answer.id === text.id ? text : answer)) : [...texts.answers, text],
    };
  });
}

/** A text that's new, approved or gone shows in the application's history too. */
function historyChanged(queryClient: QueryClient, applicationId: string) {
  void queryClient.invalidateQueries({ queryKey: applicationKey(applicationId) });
  void queryClient.invalidateQueries({ queryKey: applicationsKey });
}

type Stream = Parameters<typeof follow<WrittenText>>[0];

/** Have something written, and show every step. Done as soon as the work has begun. */
function useWriting<Wanted>(applicationId: string, begin: (wanted: Wanted) => Stream) {
  const queryClient = useQueryClient();
  const again = () => void queryClient.invalidateQueries({ queryKey: textsKey(applicationId) });
  return useMutation({
    mutationFn: (wanted: Wanted) =>
      follow<WrittenText>(begin(wanted), {
        idOf: (text) => text.id,
        onState: (text) => textChanged(queryClient, applicationId, text),
        // How many are left today has changed, and a stream that broke off isn't the end.
        onEnd: () => {
          again();
          historyChanged(queryClient, applicationId);
        },
      }),
    // It may have begun all the same, when only the answer got lost.
    onError: again,
  });
}

export function useWriteLetter(applicationId: string) {
  return useWriting(applicationId, (body: LetterInput) =>
    call<ReadableStream | null>(
      getApi().POST("/applications/{application_id}/letter", {
        params: { path: { application_id: applicationId } },
        body,
        parseAs: "stream",
      }),
    ),
  );
}

/** `own_words` is what the person would say, for the answer to build on. */
export function useWriteAnswer(applicationId: string) {
  return useWriting(applicationId, ({ id, own_words }: { id: string; own_words: string | null }) =>
    call<ReadableStream | null>(
      getApi().POST("/texts/{text_id}/draft", {
        params: { path: { text_id: id } },
        body: { own_words },
        parseAs: "stream",
      }),
    ),
  );
}

export type WriteAnswer = ReturnType<typeof useWriteAnswer>;

/** A question from the form, which still needs its answer. */
export function useAddQuestion(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: QuestionInput) =>
      call(
        getApi().POST("/applications/{application_id}/answers", {
          params: { path: { application_id: applicationId } },
          body,
        }),
      ),
    onSuccess: (text) => {
      textChanged(queryClient, applicationId, text);
      historyChanged(queryClient, applicationId);
    },
  });
}

/** Bring a letter of one's own, to have it checked. */
export function useSaveOwnLetter(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: string) =>
      call(
        getApi().PUT("/applications/{application_id}/letter", {
          params: { path: { application_id: applicationId } },
          body: { body },
        }),
      ),
    onSuccess: (letter) => {
      textChanged(queryClient, applicationId, letter);
      historyChanged(queryClient, applicationId);
    },
  });
}

/** Everything someone can do with a text that's there. */
export function useText(applicationId: string, id: string) {
  const queryClient = useQueryClient();
  const params = { path: { text_id: id } };
  const show = (text: WrittenText) => textChanged(queryClient, applicationId, text);
  const change = {
    onSuccess: show,
    // Another tab may have changed it.
    onError: () => void queryClient.invalidateQueries({ queryKey: textsKey(applicationId) }),
  };
  return {
    edit: useMutation({
      mutationFn: (body: string) => call(getApi().PUT("/texts/{text_id}", { params, body: { body } })),
      ...change,
      onSuccess: (text) => {
        show(text);
        // What only they could know is ready as soon as they've typed it.
        if (text.approved_at) historyChanged(queryClient, applicationId);
      },
    }),
    decide: useMutation({
      mutationFn: (body: { sentence: string; decision: SentenceDecision }) =>
        call(getApi().POST("/texts/{text_id}/sentences", { params, body })),
      ...change,
    }),
    correct: useMutation({
      mutationFn: (body: { sentence: string; word: string; meant: string }) =>
        call(getApi().POST("/texts/{text_id}/sentences/correct", { params, body })),
      ...change,
    }),
    sayAgain: useMutation({
      mutationFn: (body: { sentence: string; wish: string | null }) =>
        call(getApi().POST("/texts/{text_id}/sentences/again", { params, body })),
      ...change,
    }),
    goBack: useMutation({
      mutationFn: () => call(getApi().POST("/texts/{text_id}/previous", { params })),
      ...change,
    }),
    /** One letter from these paragraphs of the two versions. */
    mix: useMutation({
      mutationFn: (paragraphs: string[]) =>
        call(getApi().POST("/texts/{text_id}/mix", { params, body: { paragraphs } })),
      ...change,
    }),
    approve: useMutation({
      mutationFn: () => call(getApi().POST("/texts/{text_id}/approve", { params })),
      ...change,
      onSuccess: (text) => {
        show(text);
        historyChanged(queryClient, applicationId);
      },
    }),
    remove: useMutation({
      mutationFn: () => call(getApi().DELETE("/texts/{text_id}", { params })),
      ...change,
      onSuccess: () => {
        queryClient.setQueryData<WrittenTexts>(textsKey(applicationId), (texts) =>
          texts && {
            ...texts,
            letter: texts.letter?.id === id ? null : texts.letter,
            answers: texts.answers.filter((answer) => answer.id !== id),
          },
        );
        historyChanged(queryClient, applicationId);
      },
    }),
  };
}

export type TextActions = ReturnType<typeof useText>;

/** Saves an approved letter as a file. */
export function useDownloadText(id: string) {
  return useMutation({
    mutationFn: (format: FileFormat) =>
      download(
        getApi().GET("/texts/{text_id}/{format}", { params: { path: { text_id: id, format } }, parseAs: "blob" }),
      ),
  });
}

/** Saves an approved letter in one PDF with the CV for the same job. */
export function useDownloadWithCv(id: string) {
  return useMutation({
    mutationFn: () =>
      download(getApi().GET("/texts/{text_id}/with-cv", { params: { path: { text_id: id } }, parseAs: "blob" })),
  });
}
