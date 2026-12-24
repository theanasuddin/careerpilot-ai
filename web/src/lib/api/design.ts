import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getApi,
  type DesignChoices,
  type DesignPage,
  type DesignPreviewInput,
  type DesignReadingInput,
  type Ink,
} from "./client";
import { call } from "./errors";
import { cvLengthsKey, designKey, designPreviewsKey, designReadingsKey, noticesKey } from "./keys";

/** What someone's CV and letters look like. */
export function useDesign() {
  return useQuery({
    queryKey: designKey,
    queryFn: () => call(getApi().GET("/design")),
  });
}

/** One after the other, so that the last choice is the one that stays. */
export function useSaveDesign() {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "design" },
    mutationFn: (body: DesignChoices) => call(getApi().PUT("/design", { body })),
    onSuccess: (choices) => {
      queryClient.setQueryData<DesignPage>(designKey, (page) => (page ? { ...page, choices } : page));
      void queryClient.invalidateQueries({ queryKey: cvLengthsKey });
      void queryClient.invalidateQueries({ queryKey: designReadingsKey });
      void queryClient.invalidateQueries({ queryKey: noticesKey });
    },
  });
}

/** A new signature instead of the last one, or none any more. */
export function useSaveSignature() {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "design" },
    mutationFn: async (ink: Ink | null) => {
      if (ink) return call(getApi().PUT("/design/signature", { body: ink }));
      await call(getApi().DELETE("/design/signature"));
      return null;
    },
    onSuccess: (signature) =>
      queryClient.setQueryData<DesignPage>(designKey, (page) => (page ? { ...page, signature } : page)),
  });
}

/** Pictures of the CV or a letter with these choices. The last ones stay until the next are there.
 * The API knows the signature. It's here because the letter needs new pictures when it changes. */
export function useDesignPreview(wanted: DesignPreviewInput, signature: Ink | null) {
  return useQuery({
    queryKey: [...designPreviewsKey, wanted, wanted.show === "letter" && signature],
    queryFn: ({ signal }) => call(getApi().POST("/design/preview", { body: wanted, signal })),
    placeholderData: keepPreviousData,
  });
}

/** What software gets out of the PDF. Without any choices, it's the design they saved. */
export function useDesignReading(wanted: DesignReadingInput) {
  return useQuery({
    queryKey: [...designReadingsKey, wanted],
    queryFn: ({ signal }) => call(getApi().POST("/design/reading", { body: wanted, signal })),
  });
}
