import type { MetadataRoute } from "next";

import { SITE } from "@/lib/site";

/** Everything may be read. Pages that search engines shouldn't list say so themselves, and they
 * can only say it to someone who's let in. */
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", allow: "/" }, sitemap: `${SITE}/sitemap.xml` };
}
