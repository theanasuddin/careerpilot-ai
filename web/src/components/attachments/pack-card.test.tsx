import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, Pack, PackInput } from "@/lib/api/client";
import { anAttachment, aPack, aPart } from "@/lib/attachments.fixture";
import { saveFile } from "@/lib/save-file";

import { PackCard } from "./pack-card";

const { api, inDemo } = vi.hoisted(() => ({
  api: { GET: vi.fn(), PUT: vi.fn(), POST: vi.fn(), DELETE: vi.fn() },
  inDemo: vi.fn(() => false),
}));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
vi.mock("@/lib/save-file", () => ({ saveFile: vi.fn() }));
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: inDemo }));
vi.mock("next/navigation", () => ({ usePathname: () => "/applications/a1" }));

const says = (data: unknown) => Promise.resolve({ data, response: { ok: true, status: 200 } });
/** What goes out, as the API has it. */
let pack: Pack;

async function show(more: Partial<Pack> = {}, stage: ApplicationDetail["stage"] = "saved") {
  pack = aPack(more);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <PackCard application={{ id: "a1", stage } as ApplicationDetail} />
    </QueryClientProvider>,
  );
  await screen.findAllByRole("checkbox");
}
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const box = (name: string) => screen.getByRole<HTMLInputElement>("checkbox", { name });
const REFERENCE = { what: "reference", line: "Send references.", optional: false, how: "Ask someone you've worked with." } as const;

beforeEach(() => {
  vi.resetAllMocks();
  inDemo.mockReturnValue(false);
  api.GET.mockImplementation((path: string) =>
    path.endsWith("/pack")
      ? says(pack)
      : Promise.resolve({
          data: new Blob(["x"]),
          response: new Response(null, { headers: { "content-disposition": "attachment; filename*=UTF-8''A.zip" } }),
        }),
  );
  api.PUT.mockImplementation((_, { body }: { body: PackInput }) => {
    const goes = (key: string) => (key === "letter" || key === "cv" ? body[key] : body.attachments.includes(key));
    pack = { ...pack, is_theirs: true, parts: pack.parts.map((part) => ({ ...part, chosen: goes(part.key) })) };
    return says(pack);
  });
  api.DELETE.mockImplementation(() => {
    pack = { ...pack, is_theirs: false, parts: pack.parts.map((part) => ({ ...part, chosen: part.suggested })) };
    return says(pack);
  });
});
afterEach(cleanup);

describe("what to send", () => {
  it("is the letter and the CV, as a ZIP file or one PDF", async () => {
    await show();
    expect(screen.getByText("2 files")).toBeTruthy();
    press("2 files in a ZIP");
    await waitFor(() => expect(saveFile).toHaveBeenCalledWith(expect.any(Blob), "A.zip"));
    expect(api.GET.mock.lastCall?.[1].params).toMatchObject({ path: { application_id: "a1", format: "zip" } });
    expect(screen.getByRole("button", { name: "All in one PDF" })).toBeTruthy();
    expect(screen.getByText(/^Most forms take the files one by one/)).toBeTruthy();
  });

  it("changes with a tick, and goes back to our suggestion", async () => {
    await show({ parts: [aPart("letter"), aPart("cv"), aPart("p1")] });
    expect(screen.queryByRole("button", { name: "Back to our suggestion" })).toBeNull();
    fireEvent.click(box("Certificate p1"));
    // It counts at once.
    await waitFor(() => expect(box("Certificate p1").checked).toBe(true));
    expect(await screen.findByRole("button", { name: "3 files in a ZIP" })).toBeTruthy();
    expect(api.PUT.mock.lastCall?.[1].body).toEqual({ letter: true, cv: true, attachments: ["p1"] });
    press("Back to our suggestion");
    await waitFor(() => expect(box("Certificate p1").checked).toBe(false));
    // The same as ours isn't a choice of theirs, so it goes on following the ad.
    expect(api.DELETE).toHaveBeenCalledOnce();
  });

  it("waits for a letter that isn't approved", async () => {
    const why = "It's a draft. Approve it, and it goes along.";
    await show({ parts: [aPart("letter", { ready: false, why }), aPart("cv")] });
    expect(box("Cover letter").disabled).toBe(true);
    expect(box("Cover letter").checked).toBe(false);
    expect(screen.getByText(why)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Go to it" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Download the PDF" })).toBeTruthy();
  });

  it("warns about what a document shows, and leads to the bars", async () => {
    await show({ parts: [aPart("cv"), aPart("p1", { chosen: true, shows: ["identity_code"] })] });
    expect(screen.getByText(/^It shows your personal identity code\./)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Cover it" }).getAttribute("href")).toBe("/documents/attachments/p1?for=a1");
  });

  it("folds away what we'd leave out", async () => {
    await show({ parts: [aPart("letter"), aPart("cv"), ...["p1", "p2", "p3"].map((key) => aPart(key))] });
    const fold = screen.getByText("3 more documents that we'd leave out").closest("details")!;
    expect(within(fold).getAllByRole("checkbox", { hidden: true })).toHaveLength(3);
    // One that they pick stays there under their hand.
    fireEvent.click(within(fold).getByRole("checkbox", { name: "Certificate p2", hidden: true }));
    await waitFor(() => expect(api.PUT).toHaveBeenCalled());
    expect(within(fold).getAllByRole("checkbox", { hidden: true })).toHaveLength(3);
  });

  it("says where the ad asks for it, and that it wants one file", async () => {
    const line = "Send your CV and references as one PDF.";
    await show({
      asked: [{ what: "cv", line, optional: false, is_there: true }], one_file: line, missing: [REFERENCE],
    });
    expect(screen.getByText("The ad asks for a CV, in one file.")).toBeTruthy();
    expect(screen.getByText(line)).toBeTruthy();
    expect(screen.getByText("The ad wants one file, so take the PDF.")).toBeTruthy();
    const names = screen.getAllByRole("button").map((each) => each.textContent);
    expect(names.indexOf("All in one PDF")).toBeLessThan(names.indexOf("2 files in a ZIP"));
  });
});

describe("what's missing", () => {
  it("can be added right there, and goes along as what the ad asks for", async () => {
    await show({ missing: [REFERENCE] });
    expect(screen.getByText("The ad asks for references, which you don't have here.")).toBeTruthy();
    // A scan without words: nobody can tell what it is but the one who adds it.
    const scan = anAttachment({ id: "p9", kind: "other", label: "scan_0021", title: null, issuer: null, issued_on: null });
    api.POST.mockImplementation(() => {
      pack = { ...pack, parts: [...pack.parts, aPart("p9")], missing: [] };
      return says(scan);
    });
    const choose = api.PUT.getMockImplementation()!;
    api.PUT.mockImplementation((path, options) =>
      path === "/attachments/{attachment_id}"
        ? says({ ...scan, ...options.body, label: "Reference letter", checked: true })
        : choose(path, options),
    );
    const item = screen.getByText("Ask someone you've worked with.").closest("li")!;
    fireEvent.change(item.querySelector('input[type="file"]')!, {
      target: { files: [new File(["x"], "scan_0021.pdf", { type: "application/pdf" })] },
    });
    expect(await screen.findByText(/^Added and picked:/)).toBeTruthy();
    expect(api.PUT.mock.calls.map(([, { body }]) => body)).toEqual([
      { kind: "reference", title: null, issuer: null, issued_on: null },
      { letter: true, cv: true, attachments: ["p9"] },
    ]);
    expect(screen.getByRole("link", { name: "Reference letter" }).getAttribute("href")).toBe("/documents/attachments/p9?for=a1");
  });

  it("has no button in the demo, which takes no files", async () => {
    inDemo.mockReturnValue(true);
    await show({ missing: [{ ...REFERENCE, optional: true }] });
    expect(screen.getByText("You could add references.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Add/ })).toBeNull();
  });
});

describe("after it's sent", () => {
  it("has the same files at hand, and asks for nothing", async () => {
    await show({ missing: [REFERENCE] }, "interview");
    expect(screen.getByRole("heading", { name: "Files for this job" })).toBeTruthy();
    expect(screen.queryByText("Ask someone you've worked with.")).toBeNull();
  });
});
