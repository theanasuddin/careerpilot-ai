import { expect, fileFrom, leaveDemo, openDemo, test } from "./visitor";

test("a visitor sends documents along", async ({ page }) => {
  await openDemo(page);
  const menu = page.getByRole("navigation", { name: "Main" });
  const documents = page.getByRole("region", { name: "Certificates, diplomas and more" });
  const ofWork = documents.getByRole("listitem").filter({ hasText: "Work certificate" });

  await test.step("a personal identity code goes under a bar", async () => {
    await menu.getByRole("link", { name: "Documents" }).click();
    await expect(documents.getByRole("listitem")).toHaveCount(4);
    await expect(ofWork).toContainText("Shows your personal identity code");
    await ofWork.getByRole("link").click();
    await expect(page.getByRole("img", { name: /^Page 1 of Work certificate/ })).toBeVisible();
    await page.getByRole("button", { name: "Cover it" }).click();
    await expect(page.getByText(/^Covered: your personal identity code\./)).toBeVisible();
    const covered = await fileFrom(page, page.getByRole("button", { name: "Download the PDF" }));
    expect(covered.name).toBe("Mira-Lind-Work-Certificate-Saunavuoro.pdf");
    expect(covered.content.subarray(0, 5).toString()).toBe("%PDF-");
  });

  await test.step("a skill from a document gets onto the profile", async () => {
    await page.getByRole("button", { name: "Add Redis" }).click();
    await expect(page.getByText("It's on your profile now.")).toBeVisible();
    await page.getByRole("link", { name: "Back to documents" }).click();
    await expect(ofWork).not.toContainText("Shows your personal identity code");
    await menu.getByRole("link", { name: "Profile" }).click();
    await expect(page.getByRole("region", { name: "Skills" })).toContainText("Redis");
  });

  await test.step("a story of their own, for interviews and letters", async () => {
    const about = page.getByRole("region", { name: "More about you" });
    await about.getByRole("button", { name: "What you're proud of" }).click();
    await about.getByRole("textbox").fill("The map of late buses hangs in the student union. People still stop to look at it.");
    await about.getByRole("button", { name: "Save" }).click();
    await expect(about.getByRole("button", { name: "Edit: What you're proud of" })).toBeFocused();
  });

  await test.step("everything for one job, with names that need no change", async () => {
    await menu.getByRole("link", { name: "Applications" }).click();
    await page.getByRole("link", { name: "Backend Developer (Python)" }).click();
    const pack = page.getByRole("region", { name: "What to send" });
    await expect(pack.getByText("The ad asks for a CV, a cover letter and samples of your work.")).toBeVisible();
    // The letter is a draft, so the CV and the work sample go without it.
    await expect(pack.getByRole("checkbox", { name: "Cover letter" })).toBeDisabled();
    await expect(pack.getByRole("checkbox", { name: "Work sample, Bus times on a map" })).toBeChecked();
    await pack.getByText("3 more documents that we'd leave out").click();
    await pack.getByRole("checkbox", { name: "Reference letter, Aksel Rannik" }).click();
    const zip = await fileFrom(page, pack.getByRole("button", { name: "3 files in a ZIP" }));
    expect(zip.name).toBe("Mira-Lind-Application-Kaarnavene-Labs.zip");
    // The names of the files in it, in the order they'd go out.
    const names = zip.content.toString("latin1").match(/Mira-Lind-[\w-]+\.pdf/g);
    expect([...new Set(names)]).toEqual([
      "Mira-Lind-CV-Kaarnavene-Labs.pdf",
      "Mira-Lind-Reference-Letter-Aksel-Rannik.pdf",
      "Mira-Lind-Work-Sample-Bus-Times-on-a-Map.pdf",
    ]);
    await pack.getByRole("button", { name: "Back to our suggestion" }).click();
    await expect(pack.getByRole("button", { name: "2 files in a ZIP" })).toBeVisible();
  });

  await leaveDemo(page);
});
