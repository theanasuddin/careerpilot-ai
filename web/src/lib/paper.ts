import type { Profile } from "@/lib/api/client";

type Contact = Pick<Profile, "city" | "country" | "phone" | "email" | "links">;

/** A web address the way people write it: "github.com/mira". */
export function bareLink(link: string): string {
  return link.replace(/^https?:\/\/(?:www\.)?|\/$/gi, "");
}

/** How to reach someone, as it stands under their name on a CV or a letter. */
export function contactLine({ city, country, phone, email, links }: Contact): string[] {
  const place = [city, country].filter(Boolean).join(", ") || null;
  return [place, phone, email, ...links.map(bareLink)].filter((way) => way !== null);
}

/** What a file is called: "Mira Lind, CV, Tulva". */
export function paperName(...parts: (string | null)[]): string {
  const name = parts
    .filter(Boolean)
    .join(", ")
    .replace(/[\\/:*?"<>|\s]+/g, " ")
    .trim();
  return name.charAt(0).toUpperCase() + name.slice(1);
}
