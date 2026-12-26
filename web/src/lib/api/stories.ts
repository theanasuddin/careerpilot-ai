import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";

import type { Story } from "@/lib/stories";

import { getApi, type FullProfile } from "./client";
import { call } from "./errors";
import { allTextsKey, preparationsKey, profileKey } from "./keys";
import { profileNow } from "./undo";

const put = (stories: Story[]) => call(getApi().PUT("/profile/stories", { body: { stories } }));

/** No score depends on them, and no CV has them. Letters are checked against them, though, and they
 * help with questions in an interview. */
function storiesChanged(queryClient: QueryClient, profile: FullProfile) {
  queryClient.setQueryData(profileKey, profile);
  void queryClient.invalidateQueries({ queryKey: allTextsKey });
  void queryClient.invalidateQueries({ queryKey: preparationsKey });
}

export function useSaveStories() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: put,
    onSuccess: (profile) => storiesChanged(queryClient, profile),
  });
}

/** One more, from elsewhere in the app. */
export function useAddStory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (story: Story) => put([...(await profileNow()).stories, story]),
    onSuccess: (profile) => storiesChanged(queryClient, profile),
  });
}
