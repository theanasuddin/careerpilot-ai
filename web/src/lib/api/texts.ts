import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { getApi, type LetterInput, type SentenceDecision, type WrittenText, type WrittenTexts } from "./client";
import { call } from "./errors";
import { follow, isFollowed } from "./follow";
import { applicationKey, applicationsKey, textsKey } from "./keys";

/** The letter of an application, with what the checks make of it now. */
export function useTexts(applicationId: string) {
  return useQuery({
    queryKey: textsKey(applicationId),
    queryFn: () =>
      call(getApi().GET("/applications/{application_id}/texts", { params: { path: { application_id: applicationId } } })),
    refetchInterval: ({ state }) => {
      const letter = state.data?.letter;
      return letter?.status === "writing" && !isFollowed(letter.id) ? 2_000 : false;
    },
  });
}

function letterChanged(queryClient: QueryClient, applicationId: string, letter: WrittenText | null) {
  queryClient.setQueryData<WrittenTexts>(textsKey(applicationId), (texts) => (texts ? { ...texts, letter } : texts));
}

/** A letter that's new, approved or gone shows in the application's history too. */
function historyChanged(queryClient: QueryClient, applicationId: string) {
  void queryClient.invalidateQueries({ queryKey: applicationKey(applicationId) });
  void queryClient.invalidateQueries({ queryKey: applicationsKey });
}

/** Have a letter written. Done as soon as the work has begun. */
export function useWriteLetter(applicationId: string) {
  const queryClient = useQueryClient();
  const again = () => void queryClient.invalidateQueries({ queryKey: textsKey(applicationId) });
  return useMutation({
    mutationFn: (body: LetterInput) =>
      follow<WrittenText>(
        call<ReadableStream | null>(
          getApi().POST("/applications/{application_id}/letter", {
            params: { path: { application_id: applicationId } },
            body,
            parseAs: "stream",
          }),
        ),
        {
          idOf: (letter) => letter.id,
          onState: (letter) => letterChanged(queryClient, applicationId, letter),
          // How many are left today has changed, and a stream that broke off isn't the end.
          onEnd: () => {
            again();
            historyChanged(queryClient, applicationId);
          },
        },
      ),
    // It may have begun all the same, when only the answer got lost.
    onError: again,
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
      letterChanged(queryClient, applicationId, letter);
      historyChanged(queryClient, applicationId);
    },
  });
}

/** Everything someone can do with a letter that's there. */
export function useLetter(applicationId: string, id: string) {
  const queryClient = useQueryClient();
  const params = { path: { text_id: id } };
  const show = (letter: WrittenText) => letterChanged(queryClient, applicationId, letter);
  const change = {
    onSuccess: show,
    // Another tab may have changed it.
    onError: () => void queryClient.invalidateQueries({ queryKey: textsKey(applicationId) }),
  };
  return {
    edit: useMutation({
      mutationFn: (body: string) => call(getApi().PUT("/texts/{text_id}", { params, body: { body } })),
      ...change,
    }),
    decide: useMutation({
      mutationFn: (body: { sentence: string; decision: SentenceDecision }) =>
        call(getApi().POST("/texts/{text_id}/sentences", { params, body })),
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
    approve: useMutation({
      mutationFn: () => call(getApi().POST("/texts/{text_id}/approve", { params })),
      ...change,
      onSuccess: (letter) => {
        show(letter);
        historyChanged(queryClient, applicationId);
      },
    }),
    remove: useMutation({
      mutationFn: () => call(getApi().DELETE("/texts/{text_id}", { params })),
      ...change,
      onSuccess: () => {
        letterChanged(queryClient, applicationId, null);
        historyChanged(queryClient, applicationId);
      },
    }),
  };
}

export type LetterActions = ReturnType<typeof useLetter>;

/** Saves an approved text as a Word file. */
export function useDownloadWord(id: string, name: string) {
  return useMutation({
    mutationFn: () => call(getApi().GET("/texts/{text_id}/word", { params: { path: { text_id: id } }, parseAs: "blob" })),
    onSuccess: (file) => {
      const url = URL.createObjectURL(file as Blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${name}.docx`;
      link.click();
      // Safari reads the file a moment after the click.
      window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
    },
  });
}
