import type { Profile } from "@/lib/api/client";

type Contact = Pick<Profile, "city" | "country" | "phone" | "email" | "links">;

/** A web address the way people write it: "github.com/mira". */
export function bareLink(link: string): string {
  return link.replace(/^https?:\/\/(?:www\.)?|\/$/gi, "");
}

/** What stands under the name at the top of a letter or a CV. Word files have the same. */
export function contactLine({ city, country, phone, email, links }: Contact): { text: string; href?: string }[] {
  const place = [city, country].filter(Boolean).join(", ");
  return [
    ...(place ? [{ text: place }] : []),
    ...(phone ? [{ text: phone }] : []),
    ...(email ? [{ text: email, href: `mailto:${email}` }] : []),
    ...links.map((link) => ({ text: bareLink(link), href: link })),
  ];
}

/** "22 December 2026" */
export function longDate(date: Date): string {
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}
