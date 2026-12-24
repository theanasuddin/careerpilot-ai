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
