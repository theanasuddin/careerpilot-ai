/**
 * Takes a finished film and makes everything the site and the README need of it:
 *
 *   pnpm film:publish careerpilot.mp4 17.6
 *
 * The number is the second of the still that stands there before someone plays the film. The words
 * have to lie next to the film as careerpilot.vtt. It needs ffmpeg and takes about two minutes.
 */
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { chromium } from "@playwright/test";

import { COLORS, cover } from "./cards.mts";

const [film, second = "17.6"] = process.argv.slice(2);
if (!film) throw new Error("Which film? pnpm film:publish careerpilot.mp4");
const site = join(import.meta.dirname, "../public/film/careerpilot");
const still = join(mkdtempSync(join(tmpdir(), "film-")), "still.png");
const ffmpeg = (...options: string[]) => execFileSync("ffmpeg", ["-v", "error", "-y", ...options], { stdio: "inherit" });

copyFileSync(film.replace(/\.mp4$/, ".vtt"), `${site}.vtt`);
ffmpeg("-ss", second, "-i", film, "-frames:v", "1", still);
ffmpeg("-i", still, "-pix_fmt", "bgra", "-quality", "82", `${site}.webp`);
// Phones from a few years ago play this too, and it's half as big as the original.
ffmpeg(
  ...["-i", film, "-an", "-vf", COLORS.filter, "-c:v", "libx264", "-preset", "slow", "-tune", "animation", "-crf", "26"],
  ...["-level", "4.1", "-refs", "4", "-pix_fmt", "yuv420p", ...COLORS.tags, "-movflags", "+faststart", `${site}.mp4`],
);

// The picture that links to the film, in the README and wherever someone shares its page.
const chrome = process.env.CHROME_PATH;
const browser = await chromium.launch(chrome ? { executablePath: chrome } : { channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 1600, height: 840 } });
await page.setContent(cover(`data:image/png;base64,${readFileSync(still, "base64")}`));
await page.screenshot({
  path: join(import.meta.dirname, "../src/app/film/opengraph-image.jpg"),
  type: "jpeg",
  quality: 88,
});
await browser.close();
