import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getApi,
  type DesignChoices,
  type DesignPage,
  type DesignPreviewInput,
  type DesignReadingInput,
} from "./client";
import { call } from "./errors";
import { cvLengthsKey, designKey, designPreviewsKey, designReadingsKey } from "./keys";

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
    },
  });
}

/** Pictures of the CV or a letter with these choices. The last ones stay until the next are there. */
export function useDesignPreview(wanted: DesignPreviewInput) {
  return useQuery({
    queryKey: [...designPreviewsKey, wanted],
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
