"use client";

import DOMPurify from "dompurify";
import { useMemo } from "react";

const ALLOWED_TAGS = [
  "a", "b", "blockquote", "br", "code", "em", "h2", "h3", "h4", "h5", "h6", "hr", "i", "li",
  "ol", "p", "pre", "strong", "table", "tbody", "td", "th", "thead", "tr", "u", "ul",
];

let hooked = false;

/** The API already cleans ads. This second pass in the browser keeps us safe if it ever misses. */
export function cleanAd(html: string): string {
  if (!DOMPurify.isSupported) return "";
  if (!hooked) {
    DOMPurify.addHook("afterSanitizeAttributes", (node) => {
      if (node.tagName === "A") {
        node.setAttribute("target", "_blank");
        node.setAttribute("rel", "noopener noreferrer nofollow");
      }
    });
    hooked = true;
  }
  return DOMPurify.sanitize(html, {
    ALLOWED_TAGS,
    ALLOWED_ATTR: ["href", "target", "rel"],
    ALLOWED_URI_REGEXP: /^(?:https?:|mailto:)/i,
  });
}

export function JobAd({ html }: { html: string }) {
  const clean = useMemo(() => cleanAd(html), [html]);
  if (!clean.trim()) {
    return <p className="text-sm text-fg-muted">The employer&apos;s site doesn&apos;t give the ad text here. Open the ad to read it.</p>;
  }
  return <div className="job-ad" dangerouslySetInnerHTML={{ __html: clean }} />;
}
