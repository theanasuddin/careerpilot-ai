import { readFile } from "node:fs/promises";

import { expect, test as base, type Locator, type Page } from "@playwright/test";

export const API = process.env.API_URL ?? "https://careerpilot-api-topaz.vercel.app";

/** Fails a test when something went wrong behind the page, even if nobody would have seen it. */
export const test = base.extend<{ problems: string[] }>({
  problems: [
    async ({ page }, provide) => {
      const problems: string[] = [];
      page.on("pageerror", ({ message }) => problems.push(message));
      page.on("console", (message) => {
        if (message.type() === "error") problems.push(`${message.text()} (${message.location().url})`);
      });
      await provide(problems);
      expect(problems, "what the browser complained about").toEqual([]);
    },
    { auto: true },
  ],
});

/** Opens a copy of the demo from the first page, and waits until it's there. */
export async function openDemo(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Hi, Mira" })).toBeVisible();
}

/** What a button downloads. */
export async function fileFrom(page: Page, button: Locator): Promise<{ name: string; content: Buffer }> {
  const [file] = await Promise.all([page.waitForEvent("download"), button.click()]);
  return { name: file.suggestedFilename(), content: await readFile(await file.path()) };
}

/** Throws the copy away, so there's room for people. */
export async function leaveDemo(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", { name: "Leave the demo" }).first().click();
  await expect(page).toHaveURL("/");
}

export { expect };
