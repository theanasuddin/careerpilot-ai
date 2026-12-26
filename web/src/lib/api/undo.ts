import { useMutation, useQueryClient } from "@tanstack/react-query";

import { KIND_ORDER } from "@/lib/profile";

import { getApi, type FullProfile, type ProfileInput } from "./client";
import { ApiError, call } from "./errors";
import { profileChanged } from "./queries";

/** What the press of a button did to the profile: how it was, and how it is since. */
export type ProfileChange = { before: FullProfile; after: FullProfile };

/** The profile as it is now, whatever this tab knows of it. */
export const profileNow = () => call(getApi().GET("/profile"));

type Part = {
  /** What there is of it in a profile. */
  of: (profile: FullProfile) => unknown;
  put: (profile: FullProfile) => Promise<unknown>;
};

const basicsOf = ({ full_name, headline, city, country, phone, summary, links }: FullProfile): ProfileInput => ({
  full_name,
  headline,
  city,
  country,
  phone,
  summary,
  links,
});

/** Everything that's saved by itself. */
const PARTS: Part[] = [
  ...KIND_ORDER.map((kind): Part => {
    const of = ({ items }: FullProfile) => items.filter((item) => item.kind === kind);
    return {
      of,
      put: (profile) =>
        call(getApi().PUT("/profile/items/{kind}", { params: { path: { kind } }, body: { items: of(profile) } })),
    };
  }),
  {
    of: ({ skills }) => skills.map(({ name }) => name),
    put: ({ skills }) => call(getApi().PUT("/profile/skills", { body: { skills: skills.map(({ name }) => name) } })),
  },
  {
    of: ({ languages }) => languages,
    put: ({ languages }) => call(getApi().PUT("/profile/languages", { body: { languages } })),
  },
  {
    of: ({ own_sections }) => own_sections,
    put: ({ own_sections }) => call(getApi().PUT("/profile/sections", { body: { sections: own_sections } })),
  },
  {
    of: ({ stories }) => stories,
    put: ({ stories }) => call(getApi().PUT("/profile/stories", { body: { stories } })),
  },
  { of: basicsOf, put: (profile) => call(getApi().PUT("/me/profile", { body: basicsOf(profile) })) },
];

/** An entry gets another ID each time its list is saved. */
const said = (value: unknown) => JSON.stringify(value, (key, each: unknown) => (key === "id" ? undefined : each));

/** Puts back what changed, and nothing else. When someone has worked on the same part since, it's
 * theirs, and stays. */
async function putBack({ before, after }: ProfileChange): Promise<FullProfile> {
  const now = await profileNow();
  const changed = PARTS.filter(({ of }) => said(of(before)) !== said(of(after)));
  if (changed.some(({ of }) => said(of(now)) !== said(of(after)))) {
    throw new ApiError(409, "changed", "You've changed this part of your profile since, so we left it as it is.");
  }
  for (const { put } of changed) await put(before);
  return profileNow();
}

/** Puts skills on the profile, behind those that are there. */
export function useAddSkills() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (names: string[]): Promise<ProfileChange> => {
      const before = await profileNow();
      const skills = [...new Set([...before.skills.map(({ name }) => name), ...names])];
      return { before, after: await call(getApi().PUT("/profile/skills", { body: { skills } })) };
    },
    onSuccess: ({ after }) => profileChanged(queryClient, after),
  });
}

/** Takes the last change back. */
export function useUndoOnProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: putBack,
    onSuccess: (profile) => profileChanged(queryClient, profile),
  });
}
