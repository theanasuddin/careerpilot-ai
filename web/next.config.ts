import type { NextConfig } from "next";

/** Whom the browser talks to besides this site: our API, and Supabase for signing in. */
const SERVICES = [process.env.NEXT_PUBLIC_API_URL, process.env.NEXT_PUBLIC_SUPABASE_URL].flatMap((url) =>
  url ? [new URL(url).origin] : [],
);

// Job ads are written by strangers. They're cleaned twice before anyone sees them. If something
// ever slips through, this keeps it from loading a script or sending anything elsewhere. Pages
// are built ahead of time, so Next's own small scripts in them can't have a nonce.
const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:",
  "font-src 'self'",
  ["connect-src 'self'", ...SERVICES].join(" "),
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: CONTENT_SECURITY_POLICY },
          // For browsers that don't know frame-ancestors.
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          // The link in an email that switches it off has a key in it.
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=()" },
        ],
      },
    ];
  },
  async redirects() {
    return [
      // Saved jobs had a filter on the Jobs page before there was a board.
      {
        source: "/jobs",
        has: [{ type: "query", key: "saved", value: "yes" }],
        destination: "/applications",
        permanent: false,
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
