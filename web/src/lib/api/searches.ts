import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getApi, type SavedSearch, type SavedSearches, type SavedSearchInput } from "./client";
import { call } from "./errors";
import { searchesKey } from "./keys";

function change(queryClient: QueryClient, how: (searches: SavedSearch[]) => SavedSearch[]) {
  queryClient.setQueryData<SavedSearches>(searchesKey, (kept) => kept && { ...kept, items: how(kept.items) });
}

export function useSearches() {
  return useQuery({
    queryKey: searchesKey,
    queryFn: () => call(getApi().GET("/searches")),
  });
}

/** Under a name that's there already, the new filters take the place of the old ones. */
export function useSaveSearch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: SavedSearchInput) => call(getApi().POST("/searches", { body })),
    onSuccess: (saved) =>
      change(queryClient, (searches) =>
        searches.some((search) => search.id === saved.id)
          ? searches.map((search) => (search.id === saved.id ? saved : search))
          : [...searches, saved],
      ),
  });
}

/** For when someone opens the new jobs in it. From then on others are new. */
export function useLookedAtSearch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      call(getApi().POST("/searches/{search_id}/looked", { params: { path: { search_id: id } } })),
    onMutate: (id) =>
      change(queryClient, (searches) =>
        searches.map((search) => (search.id === id ? { ...search, new_jobs: 0 } : search)),
      ),
    onSettled: () => queryClient.invalidateQueries({ queryKey: searchesKey }),
  });
}

export function useDeleteSearch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      call(getApi().DELETE("/searches/{search_id}", { params: { path: { search_id: id } } })),
    onSuccess: (_, id) => change(queryClient, (searches) => searches.filter((search) => search.id !== id)),
  });
}
