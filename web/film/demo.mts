/**
 * Makes the video of the demo: walks through a copy of Mira's job search, films it, and puts the
 * title and the words with it. For the app on your computer:
 *
 *   WEB_URL=http://localhost:3000 pnpm film careerpilot.mp4
 *
 * It needs ffmpeg and the fonts Inter and JetBrains Mono, and takes about eight minutes. With
 * DRAFT=1 it's done in one, and it jerks.
 */
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { chromium, type Locator, type Page } from "@playwright/test";

import { Camera, STAGE, type Line } from "./camera.mts";
import { BACK, COLORS, draw, END, FONTS, FRAME, line, missing, SITE, STRIP, TITLE } from "./cards.mts";

const file = process.argv[2] ?? "careerpilot.mp4";
const folder = mkdtempSync(join(tmpdir(), "film-"));
const raw = join(folder, "raw.mkv");

const chrome = process.env.CHROME_PATH;
const browser = await chromium.launch({
  ...(chrome ? { executablePath: chrome } : { channel: "chrome" }),
  // Or the empty date fields say mm/dd/yyyy.
  env: { ...process.env, LANGUAGE: "en_GB" },
});
const context = await browser.newContext({
  baseURL: process.env.WEB_URL ?? `https://${SITE}`,
  viewport: { width: STAGE.width, height: STAGE.height },
  deviceScaleFactor: STAGE.scale,
  colorScheme: "dark",
  locale: "en-GB",
  timezoneId: "Europe/Helsinki",
});
// The app takes the system's own fonts, and on Linux those can be any.
await context.addInitScript(({ sans, mono }) => {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`:root { --font-sans: ${sans}, sans-serif } .font-mono { font-family: "${mono}", monospace }`);
  document.adoptedStyleSheets = [sheet];
}, FONTS);
const page = await context.newPage();
page.setDefaultTimeout(20_000);
const [font] = await missing(page);
if (font) throw new Error(`Install the font ${font} first, or the film won't look like the app.`);
const camera = await Camera.on(page, raw);
try {
  await walkThrough(page, camera);
  await camera.wrap();
} catch (error) {
  await page.screenshot({ path: file.replace(/\.mp4$/, ".png") });
  throw error;
}
// The copy of the demo isn't needed any more, and someone else can have the room.
await camera.off(async () => {
  await page.getByRole("button", { name: "Leave the demo" }).first().click();
  await page.waitForURL("/");
});
await cut(camera.lines, camera.seconds);
await browser.close();

async function walkThrough(page: Page, camera: Camera): Promise<void> {
  const loaded = async (...parts: Locator[]) => {
    for (const part of parts) await part.filter({ visible: true }).first().waitFor();
    await page.waitForLoadState("networkidle");
  };
  const heading = (name: string | RegExp) => page.getByRole("heading", { name });
  const goTo = async (name: string, ...parts: Locator[]) => {
    await camera.press(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }));
    await camera.off(() => loaded(heading(name), ...parts));
  };

  // Where the jobs come from
  const numbers = page.getByRole("list", { name: "Right now" });
  await camera.off(async () => {
    await page.goto("/");
    await loaded(numbers);
  });
  const [, employers] = await numbers.getByRole("listitem").allInnerTexts();
  await camera.say(`CareerPilot reads the job boards of ${parseInt(employers)} employers every four hours.`);
  await camera.hold(1);
  await camera.scrollTo(numbers, 300);
  await camera.hold(1.4);
  await camera.scrollTo(heading("Find the jobs worth applying to"), 180);
  await camera.press(page.getByRole("button", { name: "Try the demo" }).first());
  const picks = page.getByRole("region", { name: /^Picked for you/ });
  await camera.off(() => loaded(heading("Hi, Mira"), picks));

  // The day's picks
  await camera.say("This is Mira. She builds backends in Tampere, and she's looking for a job.");
  await camera.look(heading("Start here"), 1.3);
  await camera.hold(1.6);
  await camera.look(null);
  await camera.say("Every morning CareerPilot picks up to five jobs for her, here and by email.");
  await camera.scrollTo(picks, 70);
  await camera.say("It says why each one fits, and what she's missing for it.");
  const strong = picks.getByRole("listitem").filter({ hasText: "Strong" });
  await camera.look((await strong.count()) ? strong.first() : picks.getByRole("listitem").first(), 1.5);
  await camera.hold(1.8);
  await camera.look(null);

  // Why a job got its score
  await camera.scrollTo(heading("Hi, Mira"), 90);
  await camera.press(page.getByRole("link", { name: "See why a job got its score" }));
  const must = heading(/^(Must have|What they ask for)$/).last();
  await camera.off(() => loaded(must));
  await camera.say("Fixed rules score every open job against her profile, not a language model.");
  await camera.look(page.getByRole("region", { name: "How well it fits you" }), 1.45);
  await camera.hold(1.7);
  await camera.look(null);
  await camera.say("Line by line, it shows what the ad asks for and what she has for it.");
  await camera.scrollTo(must, 130);
  await camera.look(must, 1.35);
  await camera.hold(1.5);
  await camera.look(null);

  // The agent
  await goTo("Agent", heading("Agent"));
  await camera.say("She can also give the agent a goal.");
  await camera.press(page.getByRole("region", { name: "Pick a goal" }).getByRole("button").first());
  await camera.off(() => heading(/^Find new/).waitFor());
  await camera.say("It searches, reads the ads, and shows every step, here at four times the speed.");
  const yes = page.getByRole("button", { name: /^Save / });
  const facts = page.getByText(/\d tokens?, /).filter({ visible: true }).first();
  while (!(await yes.or(facts).first().isVisible())) await camera.hold(0.2);
  await camera.hold(1);
  if (await facts.isVisible()) throw new Error("This run saved nothing, so there's no question to show.");
  await camera.say("It asks before it changes anything.");
  await camera.scrollTo(yes, 540);
  await camera.look(yes, 1.3);
  await camera.press(yes);
  await camera.look(null);
  await camera.hold(1);

  // A letter
  const saved = page.getByRole("region", { name: /^Saved/ }).getByRole("listitem").filter({ hasText: "Kaarnavene Labs" });
  await goTo("Applications", saved);
  await camera.say("For a job she likes, it drafts the letter and suggests changes to her CV.");
  await camera.press(saved.getByRole("link"));
  const letter = page.getByRole("region", { name: "Cover letter" });
  const doubtful = letter.getByRole("button", { name: "Look at it" });
  await camera.off(() => loaded(doubtful));
  await camera.scrollTo(letter, 70);
  await camera.hold(0.8);
  await camera.say("One sentence here claims more than her profile does, so it's marked.");
  await camera.press(doubtful);
  const question = letter.getByText("Is this true?");
  await camera.off(() => question.waitFor());
  await camera.scrollTo(question, 300);
  await camera.look(question, 1.35);
  await camera.hold(1.8);
  await camera.press(page.getByRole("button", { name: "Take it out" }));
  await camera.look(null);
  await camera.say("Nothing counts until she approves it, and she sends it herself.");
  await camera.press(letter.getByRole("button", { name: "Approve" }));
  await camera.scrollTo(letter, 70);
  await camera.hold(1);

  // What the documents look like
  await camera.press(letter.getByRole("link", { name: "Change the design" }));
  const paper = page.getByRole("button", { name: "Look closer" });
  const isSet = page.getByRole("status").filter({ hasText: /^(Saved)?\d pages?,/ });
  await camera.off(() => loaded(paper, isSet));
  await camera.say("Letter and CV come out as PDFs set in LaTeX, in the style and typeface she picks.");
  await camera.hold(0.8);
  for (const style of ["Timeline", "Pilot"]) {
    await camera.press(page.getByRole("radiogroup", { name: "Style" }).getByText(style, { exact: true }));
    await camera.off(() => loaded(isSet));
    await camera.hold(0.7);
  }
  await camera.press(page.getByRole("radiogroup", { name: "What to look at" }).getByText("CV", { exact: true }));
  await camera.off(() => loaded(isSet));
  await camera.look(paper, 1.6);
  await camera.hold(1.5);
  await camera.look(null);
  await camera.say("She can check what an employer's software will read in them, too.");
  await camera.press(page.getByRole("button", { name: "What software reads" }));
  await camera.off(() => loaded(page.getByText("All of it comes through.")));
  await camera.hold(2.2);
  await camera.press(page.getByRole("button", { name: "Close" }));

  // The board
  await goTo("Applications", saved);
  await camera.say("The board keeps track, from the first look to the offer.");
  await camera.drag(saved, page.getByRole("region", { name: /^Applied/ }).getByRole("listitem").first());
  await camera.hold(1.5);

  // What to learn
  const next = page.getByRole("region", { name: "Worth learning next" });
  await goTo("Insights", next);
  await camera.say("And it works out which skill would bring her the most strong matches.");
  await camera.scrollTo(next, 80);
  await camera.look(next, 1.35);
  await camera.hold(2.2);
  await camera.look(null);
}

/** Title, film and last card, with the words fading in and out in the strip below. */
async function cut(lines: Line[], seconds: number): Promise<void> {
  const [opening, closing, fade] = [2.8, 5, 0.4];
  const names = lines.map((_, index) => `line${index}`);
  const words = Object.fromEntries(lines.map(({ text }, index) => [names[index], line(text)]));
  await draw(browser, { back: BACK, title: TITLE, end: END, ...words }, folder);

  const whole = opening + seconds + closing;
  const strip = FRAME.height - STRIP;
  const layers = [
    { name: "back", top: strip, from: 0, to: whole },
    ...lines.map(({ from, to }, index) => ({ name: names[index], top: strip, from: from + opening, to: to + opening })),
    { name: "title", top: 0, from: 0, to: opening },
    { name: "end", top: 0, from: opening + seconds - fade, to: whole },
  ];
  const inputs = layers.flatMap(({ name, from, to }) =>
    ["-loop", "1", "-framerate", "30", "-t", String(to - from), "-i", join(folder, `${name}.png`)],
  );
  const filters = [
    `[0]pad=${FRAME.width}:${FRAME.height},tpad=start_mode=clone:start_duration=${opening}:stop_mode=clone:stop_duration=${closing}[v0]`,
    ...layers.flatMap(({ name, top, from, to }, index) => {
      const fades = [
        ...(from > 0 ? [`fade=in:st=0:d=${fade}:alpha=1`] : []),
        ...(to < whole ? [`fade=out:st=${to - from - fade}:d=${fade}:alpha=1`] : []),
      ];
      return [
        `[${index + 1}]${["format=rgba", ...fades, `setpts=PTS+${from}/TB`].join(",")}[${name}]`,
        `[v${index}][${name}]overlay=0:${top}:eof_action=pass[v${index + 1}]`,
      ];
    }),
    `[v${layers.length}]${COLORS.filter}[whole]`,
  ];
  const speed = process.env.DRAFT ? "ultrafast" : "slow";
  const codec = ["-c:v", "libx264", "-preset", speed, "-tune", "animation", "-crf", "22", "-pix_fmt", "yuv420p", ...COLORS.tags, "-r", "30", "-movflags", "+faststart"];
  execFileSync(
    "ffmpeg",
    ["-v", "error", "-y", "-i", raw, ...inputs, "-filter_complex", filters.join(";")]
      .concat(["-map", "[whole]", "-t", String(whole), ...codec, file]),
    { stdio: "inherit" },
  );

  const at = (time: number) => new Date((time + opening) * 1000).toISOString().slice(11, 23);
  const cues = lines.map(({ text, from, to }) => `${at(from)} --> ${at(to)}\n${text}\n`);
  writeFileSync(file.replace(/\.mp4$/, ".vtt"), ["WEBVTT\n", ...cues].join("\n"));
  console.log(`${file}, ${Math.round(whole)} seconds`);
}
