import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { CommandPalette } from "./command-palette";

const { push, setOpen } = vi.hoisted(() => ({ push: vi.fn(), setOpen: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/today" }));
vi.mock("./palette-context", () => ({ usePalette: () => ({ open: true, setOpen }) }));
vi.mock("@/components/messages/message-context", () => ({ useMessageDialog: () => ({ setOpen: vi.fn() }) }));
vi.mock("@/lib/api/searches", () => ({ useSearches: () => ({ data: undefined }) }));
vi.mock("@/lib/api/client", () => ({ getApi: vi.fn() }));

const type = (value: string) => fireEvent.change(screen.getByRole("combobox"), { target: { value } });
const offers = () => screen.getAllByRole("option").map((option) => option.textContent);

beforeEach(() => {
  vi.clearAllMocks();
  // cmdk watches its size and scrolls, which jsdom doesn't know.
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  Element.prototype.scrollIntoView = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CommandPalette />
    </QueryClientProvider>,
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("offers to add the job at an address, and nothing else", () => {
  type("https://jobs.kaarnavene.example/ad/1");
  expect(offers()).toEqual(["Add the job on jobs.kaarnavene.example"]);
  fireEvent.keyDown(screen.getByRole("combobox"), { key: "Enter" });
  expect(push).toHaveBeenCalledExactlyOnceWith(`/jobs/add?url=${encodeURIComponent("https://jobs.kaarnavene.example/ad/1")}`);
  expect(setOpen).toHaveBeenCalledExactlyOnceWith(false);
});

it("leads to the page for adding a job by other words too", () => {
  type("screenshot");
  expect(offers()[0]).toBe("Add a job");
  fireEvent.click(screen.getByRole("option", { name: "Add a job" }));
  expect(push).toHaveBeenCalledExactlyOnceWith("/jobs/add");
});

it("takes other words to the search", () => {
  type("node.js");
  fireEvent.click(screen.getByRole("option", { name: "Find jobs with “node.js”" }));
  expect(push).toHaveBeenCalledExactlyOnceWith("/jobs?q=node.js");
});
