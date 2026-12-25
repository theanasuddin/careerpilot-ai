import { expect, leaveDemo, openDemo, test, type Page } from "./visitor";

// An ad on a site that we've made up. All it says, it says in words.
const SITE = "https://jobs.hiillos.example";
const THEIRS = `${SITE}/open/2041-test-engineer`;
const THEIR_PAGE = `<!doctype html>
<html lang="en">
  <head><title>Test Engineer | Hiillos Data</title></head>
  <body>
    <nav><a href="/">Home</a> <a href="/open">Open jobs</a></nav>
    <main>
      <h1>Test Engineer</h1>
      <p>Hiillos Data</p>
      <p>Turku, Finland</p>
      <p>Hiillos Data counts the birds that fly past eleven lighthouses. You'd test the software that tells a
      gull from a drone, on real recordings and in all kinds of weather.</p>
      <h2>What we're looking for</h2>
      <ul>
        <li>At least two years of experience with test automation</li>
        <li>Python and Playwright</li>
        <li>Good English, spoken and written</li>
      </ul>
      <p>The salary is €3,900 to €4,600 a month. Questions? Call Oskari Lehto, Head of Quality, tel. +358 40 555 0102.</p>
    </main>
  </body>
</html>`;

test("an ad from somewhere else becomes a job", async ({ page, context }) => {
  const check = (where: Page) => ({
    heading: where.getByRole("heading", { name: "Check what we found" }),
    title: where.getByRole("textbox", { name: /^Job title/ }),
    employer: where.getByRole("textbox", { name: /^Employer/ }),
    place: where.getByRole("textbox", { name: /^Place/ }),
    pay: where.getByRole("textbox", { name: /^Salary/ }),
    link: where.getByRole("textbox", { name: /^Link to the ad/ }),
  });
  await openDemo(page);
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Jobs" }).click();
  await page.getByRole("link", { name: "Add a job" }).click();

  await test.step("from its text", async () => {
    await page.getByRole("button", { name: "Use an example" }).click();
    const found = check(page);
    await expect(found.heading).toBeVisible();
    await expect(found.title).toHaveValue("Cloud Engineer");
    await expect(found.employer).toHaveValue("Suopursu Systems");
    await expect(found.place).toHaveValue(/^Oulu/);
    await page.getByRole("button", { name: "Add this job" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Cloud Engineer" })).toBeVisible();
    await expect(page.getByRole("region", { name: "How well it fits you" })).toContainText(/\d+/);
    await expect(page.getByText("Added by you")).toBeVisible();
    await expect(page.getByRole("link", { name: "helmi@suopursu.example" })).toBeVisible();
  });

  await test.step("a correction, and gone again", async () => {
    await page.getByRole("button", { name: "Correct" }).click();
    const dialog = page.getByRole("dialog", { name: "Correct this job" });
    await dialog.getByRole("textbox", { name: /^Job title/ }).fill("Senior Cloud Engineer");
    await dialog.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Senior Cloud Engineer" })).toBeVisible();
    await page.getByRole("button", { name: "Delete" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
    await expect(page).toHaveURL(/\/jobs$/);
  });

  await test.step("from the page that's open, with the button for the bookmarks bar", async () => {
    await page.getByRole("link", { name: "Add a job" }).click();
    const button = page.getByRole("button", { name: "Add to Landswell" });
    const code = decodeURIComponent((await button.getAttribute("href"))!.slice("javascript:".length));
    const theirs = await context.newPage();
    await theirs.route(`${SITE}/**`, (route) =>
      route.fulfill({ contentType: "text/html; charset=utf-8", body: THEIR_PAGE }),
    );
    await theirs.goto(THEIRS);
    const [ours] = await Promise.all([context.waitForEvent("page"), theirs.evaluate(code)]);
    const found = check(ours);
    await expect(found.heading).toBeVisible();
    await expect(found.title).toHaveValue("Test Engineer");
    await expect(found.employer).toHaveValue("Hiillos Data");
    await expect(found.pay).toHaveValue("€3,900 to €4,600 a month");
    await expect(found.link).toHaveValue(THEIRS);
    await expect(ours).toHaveURL(/\/jobs\/add$/);
    await ours.close();
  });

  await leaveDemo(page);
});
