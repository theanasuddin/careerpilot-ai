import { withSentryConfig } from "@sentry/nextjs/config";
import type { NextConfig } from "next";

const SENTRY_DSN = process.env.NEXT_PUBLIC_SENTRY_DSN;

/** Whom the browser talks to besides this site: our API, Supabase for signing in, and Sentry when
 * something breaks. */
const SERVICES = [process.env.NEXT_PUBLIC_API_URL, process.env.NEXT_PUBLIC_SUPABASE_URL, SENTRY_DSN].flatMap(
  (url) => (url ? [new URL(url).origin] : []),
);

// Job ads are written by strangers. They're cleaned twice before anyone sees them. If something
// ever slips through, this keeps it from loading a script or sending anything elsewhere. Pages
// are built ahead of time, so Next's own small scripts in them can't have a nonce.
const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:",
  // For listening to an answer that someone has just recorded.
  "media-src 'self' blob:",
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
          { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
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
  async rewrites() {
    const api = process.env.NEXT_PUBLIC_API_URL;
    // The button that mail programs show beside a sender posts to this address. It's one of ours,
    // like every other link in our emails.
    return api
      ? [{ source: "/emails/stop/:token", destination: `${new URL(api).origin}/emails/stop/:token` }]
      : [];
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

// With the token, Sentry gets the maps from our small files back to the code, so that an error names
// a line that someone wrote. It takes them out of the site again. The rest of what it can do to a
// build is for measuring speed.
export default SENTRY_DSN
  ? withSentryConfig(nextConfig, {
      project: "landswell-web",
      sourcemaps: { disable: !process.env.SENTRY_AUTH_TOKEN },
      buildTimeInstrumentation: false,
      autoInstrument: false,
      routeManifestInjection: false,
      suppressOnRouterTransitionStartWarning: true,
      bundleSizeOptimizations: { excludeDebugStatements: true, excludeTracing: true },
      telemetry: false,
      // Vercel sets it, and there the log says whether the maps arrived.
      silent: !process.env.CI,
    })
  : nextConfig;
