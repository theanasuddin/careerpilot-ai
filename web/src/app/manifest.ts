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
    // Puts the installed app in the Share menu of a phone. public/share.js takes what comes.
    share_target: {
      action: "/jobs/share",
      method: "POST",
      enctype: "multipart/form-data",
      params: {
        title: "title",
        text: "text",
        url: "url",
        files: [{ name: "files", accept: ["image/*", "application/pdf", ".pdf", ".docx", "text/html", ".html"] }],
      },
    },
    shortcuts: [
      { name: "Find jobs", url: "/jobs" },
      { name: "Add a job", url: "/jobs/add" },
      { name: "Your board", url: "/applications" },
      { name: "Ask the agent", url: "/agent" },
    ],
  };
}
