import type { FullProfile } from "@/lib/api/client";

type Item = FullProfile["items"][number];

/** A made-up profile for the tests, with a job, a degree and two skills. */
export function anItem(id: number, more: Partial<Item> = {}): Item {
  return {
    id,
    kind: "experience",
    title: "Software Developer",
    organization: "Tuulikello",
    location: null,
    start_date: "2024-08",
    end_date: null,
    is_current: true,
    url: null,
    highlights: ["Built the booking service"],
    on_cv: true,
    key: `key-${id}`,
    ...more,
  };
}

export const aSkill = (name: string): FullProfile["skills"][number] => ({
  slug: name.toLowerCase(),
  name,
  group: "Programming languages",
});

export function aProfile(more: Partial<FullProfile> = {}): FullProfile {
  return {
    email: "aino@example.com",
    full_name: "Aino Lumme",
    headline: "Backend developer",
    city: "Tampere",
    country: "Finland",
    phone: null,
    summary: null,
    links: [],
    updated_at: "2026-12-20T08:00:00Z",
    items: [
      anItem(1),
      anItem(2, { kind: "education", title: "MSc Computer Science", organization: "Kelohonka University" }),
    ],
    skills: [aSkill("Python"), aSkill("SQL")],
    languages: [],
    own_sections: [],
    stories: [],
    ...more,
  };
}
