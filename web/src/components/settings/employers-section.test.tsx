import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EmployersSection } from "./employers-section";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ GET: get, POST: post }) }));

const company = (id: number, name: string, open_jobs: number) => ({
  id,
  name,
  open_jobs,
  slug: name.toLowerCase(),
  ats: "ashby",
  page: `https://jobs.ashbyhq.com/${name.toLowerCase()}`,
  last_success_at: new Date().toISOString(),
  last_error: null,
});
const FOUND = {
  name: "Example",
  ats: "greenhouse",
  page: "https://job-boards.greenhouse.io/example",
  open_jobs: 12,
  examples: [
    { title: "Data Engineer", place: "Helsinki, Finland" },
    { title: "Designer", place: null },
  ],
};

const says = (data: unknown) => ({ data, response: new Response() });
const refuses = (status: number, error: object) => ({ error: { error }, response: new Response(null, { status }) });

function show(inDemo = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <EmployersSection inDemo={inDemo} />
    </QueryClientProvider>,
  );
}
const field = () => screen.getByLabelText("Add an employer") as HTMLInputElement;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
// jsdom leaves out the space before the part that only screen readers get.
const ADD = /^Add ?Example$/;
const link = (name: string | RegExp) => screen.getByRole("link", { name }) as HTMLAnchorElement;
function look(what: string) {
  fireEvent.change(field(), { target: { value: what } });
  fireEvent.submit(field());
}

beforeEach(() => {
  vi.clearAllMocks();
  get.mockResolvedValue(says([company(1, "Reaktor", 9), company(2, "Smartly", 0)]));
});
afterEach(cleanup);

describe("EmployersSection", () => {
  it("lists every employer with its jobs, once someone asks for it", async () => {
    show();
    const all = await screen.findByRole("button", { name: "All 2 employers" });
    expect(screen.queryByRole("listitem")).toBeNull();
    fireEvent.click(all);
    const lines = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(lines.map((line) => line.textContent)).toEqual(["Reaktor9 jobs", "SmartlyNo jobs now"]);
    expect(link("Reaktor").getAttribute("href")).toBe("/jobs?company=reaktor&places=all");
    expect(all.getAttribute("aria-expanded")).toBe("true");
  });

  it("finds an employer, and adds it", async () => {
    show();
    expect(button("Look for it").disabled).toBe(true);
    post.mockResolvedValueOnce(says({ known: [], found: [FOUND] }));
    look("  Example ");
    expect(await screen.findByText("Data Engineer")).toBeTruthy();
    expect(post).toHaveBeenLastCalledWith("/companies/look", { body: { what: "Example" } });
    expect(screen.getByText(/^12 open jobs in Europe/)).toBeTruthy();
    expect(link("See its board on Greenhouse").href).toBe(FOUND.page);

    post.mockResolvedValueOnce(says(company(3, "Example", 12)));
    get.mockClear();
    fireEvent.click(button(ADD));
    expect(await screen.findByText(/^Example is in\./)).toBeTruthy();
    expect(post).toHaveBeenLastCalledWith("/companies", { body: { url: FOUND.page } });
    // The button is gone, and the focus went to what comes next.
    await waitFor(() => expect(document.activeElement).toBe(link("See 12 jobs")));
    expect(get).toHaveBeenCalledWith("/companies");
  });

  it("says when it's in the list already", async () => {
    show();
    post.mockResolvedValue(says({ known: [company(1, "Reaktor", 9)], found: [] }));
    look("reaktor");
    expect(await screen.findByText(/^Reaktor is in the list already\./)).toBeTruthy();
    expect(link("See 9 jobs").getAttribute("href")).toBe("/jobs?company=reaktor&places=all");
  });

  it("says what else there is when nothing was found", async () => {
    show();
    post.mockResolvedValue(says({ known: [], found: [] }));
    look("Nobody Oy");
    expect(await screen.findByText(/^We found no job board for Nobody Oy\./)).toBeTruthy();
    expect(link("Jobs page").getAttribute("href")).toBe("/jobs");
  });

  it("says why it didn't work, beside what someone did", async () => {
    show();
    const said = "Type the name of the one you mean.";
    post.mockResolvedValueOnce(
      refuses(422, { code: "not_an_employer", message: said, fields: [{ path: "what", message: said }] }),
    );
    look("https://www.linkedin.com/company/example");
    expect(await screen.findByText(said)).toBeTruthy();
    expect(field().getAttribute("aria-invalid")).toBe("true");

    post.mockResolvedValueOnce(says({ known: [], found: [FOUND] }));
    look("Example");
    await screen.findByText("Data Engineer");
    expect(screen.queryByText(said)).toBeNull();
    post.mockResolvedValueOnce(refuses(409, { code: "too_many_jobs", message: "There's no room for that many." }));
    fireEvent.click(button(ADD));
    expect(await screen.findByText("There's no room for that many.")).toBeTruthy();
    expect(button(ADD).disabled).toBe(false);
  });

  it("only shows them in the demo", async () => {
    show(true);
    expect(screen.getByText(/With an account you can add others\.$/)).toBeTruthy();
    expect(await screen.findByRole("button", { name: "All 2 employers" })).toBeTruthy();
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});
