import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getApi, type WritingChoices, type WritingPage } from "./client";
import { call } from "./errors";
import { allTextsKey, writingKey } from "./keys";

/** How someone writes, and how their letters should sound. */
export function useWriting() {
  return useQuery({
    queryKey: writingKey,
    queryFn: () => call(getApi().GET("/writing")),
  });
}

/** Whatever changes here comes back as a whole page. Letters get their remarks by it, too. */
function useChange<Wanted>(change: (wanted: Wanted) => Promise<WritingPage>) {
  const queryClient = useQueryClient();
  return useMutation({
    // One after the other, so that the last choice is the one that stays.
    scope: { id: "writing" },
    mutationFn: change,
    onSuccess: (page) => {
      queryClient.setQueryData<WritingPage>(writingKey, page);
      void queryClient.invalidateQueries({ queryKey: allTextsKey });
    },
  });
}

export function useSaveWriting() {
  return useChange((body: WritingChoices) => call(getApi().PUT("/writing", { body })));
}

/** A text of their own, pasted or in a file. */
export function useAddSample() {
  return useChange((sample: string | File) => {
    if (typeof sample === "string") return call(getApi().POST("/writing/samples", { body: { text: sample } }));
    return call(
      getApi().POST("/writing/samples/file", {
        // The generated type calls a file a string.
        body: { file: sample as unknown as string },
        bodySerializer: () => {
          const form = new FormData();
          form.append("file", sample);
          return form;
        },
      }),
    );
  });
}

export function useRemoveSample() {
  return useChange((id: string) =>
    call(getApi().DELETE("/writing/samples/{sample_id}", { params: { path: { sample_id: id } } })),
  );
}
