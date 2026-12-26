import { expect, fileFrom, leaveDemo, openDemo, test } from "./visitor";

/** A day two weeks from now, the way people write it: "Thursday 14 January". */
const LATER = new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long" })
  .format(Date.now() + 14 * 24 * 60 * 60 * 1_000)
  .replace(",", "");
const INVITATION = `Hi Mira,

Thank you for today! We'd like to invite you to a final interview on ${LATER} at 10:30, at our office,
Satamakatu 5, Tampere. It takes about an hour. You'll meet Ilona Aalto, our Head of Engineering.

Best regards,
Petra Salo`;

test("a visitor gets ready for an interview", async ({ page }) => {
  await openDemo(page);
  await page.getByRole("link", { name: "Practise for an interview" }).click();
  const title = page.getByRole("heading", { level: 1, name: "Interview at Pikkulokki Logistics" });
  await expect(title).toBeVisible();
  const work = page.getByRole("region", { name: "Likely questions" }).getByRole("region", { name: "The work" });
  const questions = work.getByRole("listitem").filter({ has: page.getByRole("heading", { level: 4 }) });
  // One that she hasn't practised yet.
  const question = questions.filter({ hasNotText: /Ready|Practised/ }).first();
  const [asked] = (await question.getByRole("heading").innerText()).split("\n");

  await test.step("what on her profile answers a question", async () => {
    await question.getByRole("button").first().click();
    await expect(question.getByText(/Saunavuoro/).first()).toBeVisible();
  });

  await test.step("the page for the day, and a file for the calendar", async () => {
    const day = await fileFrom(page, page.getByRole("button", { name: "Page for the day (PDF)" }));
    expect(day.name).toMatch(/^Interview-Pikkulokki-Logistics-\d+-\w+\.pdf$/);
    expect(day.content.subarray(0, 5).toString()).toBe("%PDF-");
    await page.getByRole("button", { name: "Add to calendar" }).click();
    const file = await fileFrom(page, page.getByRole("menuitem", { name: "A file for any other calendar" }));
    expect(file.name).toBe("Interview-Pikkulokki-Logistics.ics");
    expect(file.content.toString()).toContain("BEGIN:VEVENT");
  });

  await test.step("an answer, and what to make of it", async () => {
    await question.getByRole("link", { name: "Practise this one" }).click();
    await expect(page.getByRole("heading", { level: 2, name: asked })).toBeVisible();
    await page
      .getByRole("textbox", { name: "Write it the way you'd say it" })
      .fill(
        "At Saunavuoro I built the booking service in Python and FastAPI. Searches took two seconds, so I looked " +
          "at the slow queries and added the index they needed. Now they take 300 milliseconds.",
      );
    await page.getByRole("button", { name: "Get feedback" }).click();
    const said = page.getByRole("region", { name: "Your answer, as they'd hear it" });
    await expect(said.getByRole("listitem").filter({ hasText: "What works" })).toContainText("300 milliseconds");
    await said.getByRole("button", { name: "Back to your preparation" }).click();
    await expect(title).toBeVisible();
    await expect(questions.filter({ hasText: asked })).toContainText("Practised");
  });

  await test.step("the next round, from its invitation", async () => {
    await page.getByRole("button", { name: "Add another" }).click();
    const dialog = page.getByRole("dialog", { name: "Add an interview" });
    await dialog.getByRole("textbox", { name: /^The invitation/ }).fill(INVITATION);
    await dialog.getByRole("button", { name: "Read it" }).click();
    await expect(dialog.getByRole("textbox", { name: "What", exact: true })).toHaveValue("Final interview");
    await expect(dialog.getByLabel(/^Time/)).toHaveValue("10:30");
    await expect(dialog.getByLabel(/^Length/)).toHaveValue("60");
    await expect(dialog.getByRole("textbox", { name: /^Address/ })).toHaveValue("Satamakatu 5, Tampere");
    await expect(dialog.getByRole("textbox", { name: /^Who you'll meet/ })).toHaveValue(/^Ilona Aalto/);
    await dialog.getByRole("button", { name: "Add it" }).click();
    await expect(page.getByRole("list", { name: "After that" })).toContainText("Final interview");
  });

  await leaveDemo(page);
});
