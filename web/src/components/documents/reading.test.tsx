import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { DesignReading } from "@/lib/api/client";

import { ReadingButton } from "./reading";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ POST: post }) }));
const copy = vi.fn();

const READING: DesignReading = {
  text: "Mira Lind\nBackend developer",
  plain: "Mira Lind\nBackend developer\n\nSKILLS\nPython",
  parts: [
    { part: "contact", found: 6, of: 6 },
    { part: "skills", found: 12, of: 12 },
    { part: "experience", found: 2, of: 2 },
  ],
};

const says = (reading: Partial<DesignReading> = {}) => ({ data: { ...READING, ...reading }, response: new Response() });

function open(show: "cv" | "letter" = "cv") {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ReadingButton paper={{ show, application: "b" }} />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "What software reads" }));
}
const found = async () =>
  within(await screen.findByRole("list", { name: "What it finds" }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);

beforeEach(() => {
  vi.clearAllMocks();
  post.mockResolvedValue(says());
  copy.mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: copy } });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows what's in the text of a PDF, and copies it for a form", async () => {
  open();
  expect(await found()).toEqual(["Contact details", "Skills, 12 of 12", "Work experience, 2 of 2"]);
  expect(post).toHaveBeenCalledExactlyOnceWith(
    "/design/reading",
    expect.objectContaining({ body: { show: "cv", application: "b" } }),
  );
  expect(screen.getByText("All of it comes through.")).toBeTruthy();
  const lines = within(screen.getByRole("region", { name: "The text in the PDF" })).getAllByText(/./);
  expect(lines.map((line) => line.textContent)).toEqual(["Mira Lind", "Backend developer"]);

  fireEvent.click(screen.getByRole("button", { name: "Copy it as text" }));
  expect(await screen.findByRole("button", { name: "Copied" })).toBeTruthy();
  expect(copy).toHaveBeenCalledExactlyOnceWith(READING.plain);
});

it("says what's missing", async () => {
  const parts: DesignReading["parts"] = [
    { part: "contact", found: 5, of: 6 },
    { part: "letter", found: 4, of: 4 },
  ];
  post.mockResolvedValue(says({ parts }));
  open("letter");
  expect(await found()).toEqual(["Contact details, 5 of 6", "The letter"]);
  expect(screen.getByText(/Some of it doesn't come through/)).toBeTruthy();
  expect(screen.queryByText("All of it comes through.")).toBeNull();
});

it("tries again when the PDF didn't come out", async () => {
  const error = { code: "not_set", message: "We couldn't make a PDF of this, and we've been told why." };
  post.mockResolvedValueOnce({ error: { error }, response: new Response(null, { status: 500 }) });
  open();
  expect(await screen.findByText(error.message)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await found()).toHaveLength(3);
});
