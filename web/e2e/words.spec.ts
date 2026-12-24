import { expect, leaveDemo, openDemo, test } from "./visitor";

/** Puts what the models wrote for the demo in the log, so that someone can read it there. */
test("what the models wrote", async ({ page }) => {
  test.setTimeout(240_000);
  const note = (title: string, text: string) => console.log(`\n== ${title}\n${text.replace(/\n{2,}/g, "\n")}`);
  await openDemo(page);
  note("Picks", await page.getByRole("region", { name: /^Picked for you/ }).innerText());

  await page.getByRole("link", { name: "See why a job got its score" }).click();
  const match = page.getByRole("region", { name: "This match in words" });
  await expect(match).toBeVisible();
  await page.waitForLoadState("networkidle");
  note(await page.getByRole("heading", { level: 1 }).innerText(), await match.innerText());

  const openAgent = () => page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Agent" }).click();
  await openAgent();
  const goals = page.getByRole("region", { name: "Pick a goal" }).getByRole("button");
  await expect(goals.first()).toBeVisible();
  for (let index = 0; index < (await goals.count()); index++) {
    await test.step(`goal ${index + 1}`, async () => {
      await goals.nth(index).click();
      const run = page.getByRole("main").filter({ visible: true });
      const yes = page.getByRole("button", { name: /^Save / });
      const facts = page.getByText(/\d tokens?, /).filter({ visible: true }).first();
      await expect(yes.or(facts).first()).toBeVisible({ timeout: 60_000 });
      if (await yes.isVisible()) {
        note("It asks", await run.innerText());
        await yes.click();
      }
      await expect(facts).toBeVisible({ timeout: 60_000 });
      note("It says", await run.innerText());
      await openAgent();
      await expect(goals.first()).toBeVisible();
    });
  }
  await leaveDemo(page);
});
