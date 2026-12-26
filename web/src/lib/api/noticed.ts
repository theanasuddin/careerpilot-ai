import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getApi, type Notices } from "./client";
import { call } from "./errors";
import { noticesKey } from "./keys";
import { profileChanged } from "./queries";
import { profileNow, type ProfileChange } from "./undo";

/** What people would miss in someone's CV, or stumble over. */
export function useNotices() {
  return useQuery({
    queryKey: noticesKey,
    queryFn: () => call(getApi().GET("/profile/cv/noticed")),
  });
}

/** Say that one of them is fine the way it is, or that it isn't after all. */
export function useLeaveNotice() {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "notices" },
    mutationFn: (body: { key: string; left: boolean }) => call(getApi().PUT("/profile/cv/noticed", { body })),
    onMutate: async ({ key, left }) => {
      // A list that's on its way would bring it back for a moment.
      await queryClient.cancelQueries({ queryKey: noticesKey });
      queryClient.setQueryData<Notices>(noticesKey, (found) =>
        found
          ? { notices: found.notices.map((notice) => (notice.key === key ? { ...notice, left } : notice)) }
          : found,
      );
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: noticesKey }),
  });
}

/** Put a typo right, everywhere it stands on the profile. What it was like before comes back too, so
 * that it can be undone. */
export function useCorrectTypo() {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "notices" },
    mutationFn: async (body: { word: string; meant: string }): Promise<ProfileChange> => {
      const before = await profileNow();
      return { before, after: await call(getApi().POST("/profile/cv/noticed/correct", { body })) };
    },
    onMutate: async ({ word }) => {
      await queryClient.cancelQueries({ queryKey: noticesKey });
      queryClient.setQueryData<Notices>(noticesKey, (found) =>
        found ? { notices: found.notices.filter((notice) => notice.word !== word) } : found,
      );
    },
    onSuccess: ({ after }) => profileChanged(queryClient, after),
    onError: () => queryClient.invalidateQueries({ queryKey: noticesKey }),
  });
}
