import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { anAttachment } from "@/lib/attachments.fixture";
import type { AttachmentDetail } from "@/lib/api/client";

import { AttachmentsSection } from "./attachments-section";

const { api, push } = vi.hoisted(() => ({ api: { GET: vi.fn(), POST: vi.fn() }, push: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/documents" }));
// jsdom draws no pictures.
vi.mock("@/lib/pictures", () => ({ asPages: (files: File[]) => Promise.resolve(files) }));

const says = (data: unknown) => Promise.resolve({ data, response: { ok: true, status: 200 } });
const refuses = (message: string) =>
  Promise.resolve({ error: { error: { code: "x", message } }, response: { ok: false, status: 422 } });
/** What the API has. */
let there: AttachmentDetail[];

async function show(...attachments: AttachmentDetail[]) {
  there = attachments;
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AttachmentsSection />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 3, name: /^Add / });
}
const file = (name: string, type = "application/pdf") => new File(["x"], name, { type });
const choose = (...files: File[]) =>
  fireEvent.change(document.querySelector('input[type="file"]')!, { target: { files } });
/** The files that went to the API, a list for each document. */
const sent = () =>
  api.POST.mock.calls.map(([, { bodySerializer }]) => bodySerializer().getAll("files").map(({ name }: File) => name));

beforeEach(() => {
  vi.resetAllMocks();
  api.GET.mockImplementation(() =>
    says({ items: there, bytes_used: 62_000, bytes_at_most: 40_000_000, items_at_most: 40 }),
  );
  api.POST.mockImplementation((_, { body }) => says(anAttachment({ id: body.file_name, was_there: false } as object)));
});
afterEach(cleanup);

describe("the documents", () => {
  it("say what to look at, one thing for each", async () => {
    await show(
      anAttachment({ id: "a", shows: ["identity_code", "birth_date"], offers: 2 }),
      anAttachment({ id: "b", kind: "other", label: "scan_0021", offers: 1 }),
      anAttachment({ id: "c", label: "Certificate, Garden planning", offers: 2 }),
      anAttachment({ id: "d", label: "Reference letter" }),
    );
    expect(await screen.findByText("4 documents, 62 KB of 40 MB")).toBeTruthy();
    const [first, second, third, last] = screen.getAllByRole("listitem");
    expect(within(first).getByText("Shows your personal identity code and your date of birth")).toBeTruthy();
    expect(within(first).queryByText(/for your profile/)).toBeNull();
    expect(within(second).getByText("Say what it is")).toBeTruthy();
    expect(within(third).getByText("2 things for your profile")).toBeTruthy();
    expect(within(last).getByRole("link", { name: "Reference letter" }).getAttribute("href")).toBe("/documents/attachments/d");
  });

  it("go to the page of the one that was added", async () => {
    await show();
    choose(file("todistus.pdf"));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/documents/attachments/todistus.pdf"));
    expect(sent()).toEqual([["todistus.pdf"]]);
  });

  it("say what went wrong with one of several, and keep the rest", async () => {
    await show();
    api.POST.mockImplementationOnce(() => refuses("We couldn't open it."));
    choose(file("broken.pdf"), file("diploma.pdf"), file("course.pdf"));
    expect(await screen.findByText("broken.pdf: We couldn't open it.")).toBeTruthy();
    expect(sent()).toEqual([["broken.pdf"], ["diploma.pdf"], ["course.pdf"]]);
    // There's more than one page to go to, so it stays here.
    expect(push).not.toHaveBeenCalled();
    expect(screen.getByText("2 documents added.")).toBeTruthy();
  });

  it("turn a Word file away before it's sent", async () => {
    await show();
    choose(file("Diploma.docx", ""));
    expect(await screen.findByText(/^Diploma\.docx is a Word file\./)).toBeTruthy();
    expect(api.POST).not.toHaveBeenCalled();
  });
});

describe("several photos", () => {
  const photos = () => [file("1.jpg", "image/jpeg"), file("2.jpg", "image/jpeg")];

  it("can be the pages of one document", async () => {
    await show();
    choose(...photos());
    expect(await screen.findByText("Are these 2 photos the pages of one document?")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Yes, one document" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    expect(sent()).toEqual([["1.jpg", "2.jpg"]]);
  });

  it("can be two documents", async () => {
    await show();
    choose(...photos());
    fireEvent.click(await screen.findByRole("button", { name: "No, 2 documents" }));
    expect(await screen.findByText("2 documents added.")).toBeTruthy();
    expect(sent()).toEqual([["1.jpg"], ["2.jpg"]]);
  });

  it("don't make a book", async () => {
    await show();
    choose(...Array.from({ length: 13 }, (_, page) => file(`${page}.jpg`, "image/jpeg")));
    fireEvent.click(await screen.findByRole("button", { name: "Yes, one document" }));
    expect(await screen.findByText(/^Up to 12 photos make one document\./)).toBeTruthy();
    expect(api.POST).not.toHaveBeenCalled();
  });
});
