import type { MetadataRoute } from "next";

import { ABOUT } from "@/lib/site";

/** For people who put the app on their phone's home screen or in their dock. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Landswell",
    short_name: "Landswell",
    description: ABOUT,
    id: "/",
    start_url: "/today",
    display: "standalone",
    background_color: "#0f0f0f",
    theme_color: "#0f0f0f",
    categories: ["business", "productivity"],
    icons: [
      { src: "/icons/192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Find jobs", url: "/jobs" },
      { name: "Your board", url: "/applications" },
      { name: "Ask the agent", url: "/agent" },
    ],
  };
}
