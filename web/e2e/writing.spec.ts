import { expect, leaveDemo, openDemo, test } from "./visitor";

const THEIRS = `I think you should just come over and see it for yourself. We've been at it since March, and honestly it's quite a mess, but a good one. The kitchen is done, more or less. The floor isn't, and nobody knows why the light in the hall goes off when you open the fridge.

So here's my plan. You bring the drill, I'll make soup, and we don't talk about the budget before we've eaten. Does Saturday work for you? If it rains we'll do the hall, and if it doesn't we'll sit outside and pretend that we did. I've asked Mikko too, but you know how he is with Saturdays. His sister might come instead, and she's quite good with lamps.`;

test("a visitor has letters sound like them", async ({ page }) => {
  test.setTimeout(180_000);
  await openDemo(page);
  const menu = page.getByRole("navigation", { name: "Main" });

  await test.step("texts of their own in place of Mira's", async () => {
    await menu.getByRole("link", { name: "Documents" }).click();
    await page.getByRole("link", { name: "How you write" }).click();
    await expect(page.getByRole("radio", { name: "Like you" })).toBeChecked();
    const own = page.getByRole("region", { name: "Your own way" });
    const texts = own.getByRole("list", { name: "Your texts" }).getByRole("listitem");
    await expect(texts).toHaveCount(2);
    for (const left of [1, 0]) {
      await texts.first().getByRole("button", { name: /^Delete / }).click();
      await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
      await expect(texts).toHaveCount(left);
    }
    // With nothing of theirs to go by, it's whatever suits the ad.
    await expect(page.getByRole("radio", { name: "Whatever suits the ad" })).toBeChecked();
    await own.getByRole("textbox", { name: "Something you wrote" }).fill(THEIRS);
    await own.getByRole("button", { name: "Add this text" }).click();
    await expect(own.getByText(/^Half of them have \d+ words or fewer\.$/)).toBeVisible();
    await expect(page.getByRole("radio", { name: "Like you" })).toBeChecked();
    await own.getByText("Medium", { exact: true }).click();
    await expect(own.getByRole("button", { name: "Back to what we found" })).toBeVisible();
  });

  await test.step("two drafts to choose from", async () => {
    await menu.getByRole("link", { name: "Today" }).click();
    await page.getByRole("link", { name: "Settle a sentence in a cover letter" }).click();
    const letter = page.getByRole("region", { name: "Cover letter" });
    await expect(letter.getByRole("button", { name: "Edit" })).toBeVisible();
    // There may be only one recording while the models are still writing the others.
    const pick = letter.getByRole("button", { name: "Pick a tone" });
    if (!(await pick.isVisible())) return;
    await pick.click();
    await page.getByText("Plain", { exact: true }).filter({ visible: true }).click();
    const two = page.getByRole("button", { name: "Watch two to choose from" });
    if (!(await two.isVisible())) return;
    await two.click();
    await expect(letter.getByText(/^There are two drafts\. This one begins with/)).toBeVisible({ timeout: 90_000 });
    await letter.getByRole("link", { name: "Compare them" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Two drafts" })).toBeVisible();
    const second = page.getByRole("group", { name: "Paragraph 2" }).getByRole("radio", { name: "Draft B" });
    // The button itself can't be seen, and its paragraph is the label.
    await second.check({ force: true });
    await expect(page.getByText(/with paragraphs from both/)).toBeVisible();
    await page.getByRole("button", { name: "Use this letter" }).click();
    await expect(letter.getByText(/^A draft in a plain tone/)).toBeVisible();
    await expect(letter.getByText(/^There are two drafts/)).toBeHidden();
  });

  await leaveDemo(page);
});
