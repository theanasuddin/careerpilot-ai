import { expect, leaveDemo, openDemo, test, watchLetter } from "./visitor";

const note = (title: string, text: string) => console.log(`\n== ${title}\n${text.replace(/\n{2,}/g, "\n")}`);

/** Puts what the models wrote for the demo in the log, so that someone can read it there. */
test("what the models wrote", async ({ page }) => {
  test.setTimeout(240_000);
  await openDemo(page);
  note("Picks", await page.getByRole("region", { name: /^Picked for you/ }).innerText());

  await page.getByRole("link", { name: "See why a job got its score" }).click();
  const match = page.getByRole("region", { name: "This match in words" });
  await expect(match).toBeVisible();
  await page.waitForLoadState("networkidle");
  note(await page.getByRole("heading", { level: 1 }).innerText(), await match.innerText());

  const menu = page.getByRole("navigation", { name: "Main" });
  await menu.getByRole("link", { name: "Today" }).click();
  await page.getByRole("link", { name: "Settle a sentence in a cover letter" }).click();
  const letter = page.getByRole("region", { name: "Cover letter" });
  if (await watchLetter(letter)) {
    await letter.getByText("How it was written").click();
    for (const changes of await letter.getByText(/^Show \d+ changes?$/).all()) await changes.click();
    note("The letter", await letter.innerText());
  } else {
    note("The letter", "No model has written one to show yet.");
  }

  await test.step("the interview", async () => {
    await menu.getByRole("link", { name: "Today" }).click();
    await page.getByRole("link", { name: "Practise for an interview" }).click();
    const likely = page.getByRole("region", { name: "Likely questions" });
    const questions = likely.getByRole("listitem").filter({ has: page.getByRole("heading", { level: 4 }) });
    await expect(questions.first()).toBeVisible();
    note("The questions", await likely.innerText());
    note("For them", await page.getByRole("region", { name: "What to ask them" }).innerText());
    // Two answers that she has practised, one of them out loud.
    const practised = questions.filter({ hasText: "Practised" });
    for (let index = 0; index < (await practised.count()); index++) {
      await practised.nth(index).getByRole("button").first().click();
      await practised.nth(index).getByRole("link", { name: "Practise this one" }).click();
      await page.getByRole("button", { name: /earlier answers?$/ }).click();
      note("An answer", await page.getByRole("main").filter({ visible: true }).innerText());
      await page.getByRole("link", { name: "Back to your preparation" }).click();
      await expect(practised.first()).toBeVisible();
    }
  });

  const openAgent = () => menu.getByRole("link", { name: "Agent" }).click();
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

test("the letter in every tone", async ({ page }) => {
  test.skip(process.env.EVERY_TONE !== "true", "It takes minutes, so it only runs when someone asks for it.");
  test.setTimeout(600_000);
  await openDemo(page);
  await page.getByRole("link", { name: "Settle a sentence in a cover letter" }).click();
  const letter = page.getByRole("region", { name: /^(?:Cover letter|A new draft)$/ });
  await letter.getByRole("button", { name: "Pick a tone" }).click();
  const tones = await letter.getByRole("radio").evaluateAll((all) => all.map((radio) => radio.closest("label")!.innerText));
  /** The steps and what each of them changed. They stay open when the other version comes. */
  const openAll = () => letter.locator("details").evaluateAll((all) => all.forEach((each) => ((each as HTMLDetailsElement).open = true)));
  for (const tone of tones) {
    await test.step(tone, async () => {
      if (!(await letter.getByRole("radio").count())) {
        await letter.getByRole("button", { name: "More for this letter" }).click();
        await page.getByRole("menuitem", { name: "Write a new draft" }).click();
      }
      await letter.getByText(tone, { exact: true }).click();
      const two = letter.getByRole("button", { name: "Watch two to choose from" });
      const watch = (await two.isVisible()) ? two : letter.getByRole("button", { name: "Watch it being written" });
      const isTwo = watch === two;
      await watch.click();
      await expect(letter.getByRole("list", { name: "Steps" })).toBeVisible();
      await expect(letter.getByRole("button", { name: "Edit" })).toBeVisible({ timeout: 120_000 });
      await openAll();
      note(`${tone}${isTwo ? ", the second" : ""}`, await letter.innerText());
      if (!isTwo) return;
      await letter.getByRole("button", { name: "More for this letter" }).click();
      const said = await letter.innerText();
      await page.getByRole("menuitem", { name: "Switch to the other version" }).click();
      await expect.poll(() => letter.innerText()).not.toBe(said);
      await openAll();
      note(`${tone}, the first`, await letter.innerText());
    });
  }
  await leaveDemo(page);
});
