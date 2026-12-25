/**
 * Takes the README's pictures of the app, in both themes, from a copy of the demo:
 *
 *   pnpm brand:screens              of the live app
 *   WEB_URL=http://localhost:3000 pnpm brand:screens
 *
 * Inter has to be installed. It takes half a minute.
 */
import { join } from "node:path";

import { chromium, type Page } from "@playwright/test";

const folder = join(import.meta.dirname, "../../docs/images");
const chrome = process.env.CHROME_PATH;
const browser = await chromium.launch({
  ...(chrome ? { executablePath: chrome } : { channel: "chrome" }),
  // Or the empty date fields say mm/dd/yyyy.
  env: { ...process.env, LANGUAGE: "en_GB" },
});

const VIEWS: Record<string, (page: Page) => Promise<void>> = {
  async job(page) {
    await page.goto("/applications");
    await page.getByRole("link", { name: "Backend Developer (Python)" }).first().click();
    await page.getByRole("link", { name: "See the ad" }).click();
    await page.getByRole("heading", { name: "This match in words" }).waitFor();
  },
  async letter(page) {
    await page.goto("/today");
    await page.getByRole("link", { name: "Settle a sentence in a cover letter" }).click();
    const title = page.locator("h2:visible", { hasText: "Cover letter" });
    await title.waitFor();
    await page.getByRole("button", { name: "Look at it" }).click();
    await toTheTop(page, title, 48);
  },
  async design(page) {
    await page.goto("/documents/design");
    await page.getByRole("img", { name: "The CV" }).waitFor();
    await page.getByRole("radio", { name: "Shoreline", exact: true }).check({ force: true });
    // The preview follows, and the word "Saved" goes by itself.
    await page.waitForTimeout(5000);
    await page.evaluate(() => scrollTo(0, 0));
  },
};

async function toTheTop(page: Page, part: ReturnType<Page["locator"]>, room: number): Promise<void> {
  const box = await part.boundingBox();
  await page.evaluate((by) => scrollBy(0, by), (box?.y ?? 0) - room);
}

const wanted = process.argv.slice(2);
await Promise.all(
  (["dark", "light"] as const).map(async (theme) => {
    const context = await browser.newContext({
      baseURL: process.env.WEB_URL ?? "https://landswell.vercel.app",
      viewport: { width: 1280, height: 800 },
      deviceScaleFactor: 1.5,
      colorScheme: theme,
      locale: "en-GB",
      timezoneId: "Europe/Helsinki",
    });
    // The app takes the system's own typefaces, and on Linux those can be any.
    await context.addInitScript(() => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(':root { --font-sans: "Inter", sans-serif }');
      document.adoptedStyleSheets = [sheet];
    });
    const page = await context.newPage();
    page.setDefaultTimeout(20_000);
    await page.goto("/demo");
    await page.getByRole("button", { name: "Open the demo" }).click();
    await page.waitForURL("**/today");
    for (const [name, show] of Object.entries(VIEWS)) {
      if (wanted.length && !wanted.includes(name)) continue;
      await show(page);
      await page.waitForLoadState("networkidle");
      await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
      await page.mouse.move(2, 500);
      await page.waitForTimeout(600);
      await page.screenshot({ path: join(folder, `${name}-${theme}.png`) });
    }
    // Someone else can have the room.
    await page.getByRole("button", { name: "Leave the demo" }).first().click();
    await page.waitForURL("/");
  }),
);
await browser.close();
