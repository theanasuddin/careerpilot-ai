import type { Metadata } from "next";

/** Where the app lives. Its older addresses lead here. */
export const SITE = "https://landswell.vercel.app";
export const REPOSITORY = "https://github.com/theanasuddin/landswell";
export const AUTHOR = { name: "Anas Uddin", url: "https://anas-uddin.vercel.app" };

export const ABOUT =
  "Landswell reads employers' job boards every four hours, scores each opening against your CV, says why it fits, and helps with the application and the interview.";

/** The pages that anyone may find. Everything else needs an account. */
export const PUBLIC_PAGES = ["/", "/demo", "/film", "/privacy"] as const;

/** What one of them tells search engines, and the apps where people share a link to it. */
export function publicPage(path: (typeof PUBLIC_PAGES)[number], title: string, description: string): Metadata {
  return {
    title: { absolute: title },
    description,
    alternates: { canonical: path },
    openGraph: { url: path, type: "website", siteName: "Landswell", locale: "en_GB" },
    twitter: { card: "summary_large_image" },
    robots: { index: true, follow: true, "max-image-preview": "large", "max-snippet": -1, "max-video-preview": -1 },
  };
}
