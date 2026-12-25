import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Contact, Job } from "@/lib/api/client";

import { ContactsCard } from "./contacts-card";
import { CorrectJob } from "./correct-job";

const api = { PUT: vi.fn() };
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));

const NEEA: Contact = { name: "Neea Turunen", role: "Engineering Manager", email: null, phone: "+358 40 123 4567" };
const JOB = {
  id: 5,
  title: "Backend Developer",
  company: { name: "Kaarnavene Labs" },
  location_text: "Tampere",
  work_mode: "hybrid",
  employment_type: null,
  closes_on: "2027-01-17",
  closing_text: "Apply by 17 January 2027.",
  salary: "€5,000 a month",
  salary_text: null,
  contacts: [NEEA],
  url: "https://jobs.kaarnavene.example/ad/1",
} as unknown as Job;

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const fill = (name: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(name), { target: { value } });
const sent = () => api.PUT.mock.lastCall?.[1].body;

beforeEach(() => {
  vi.resetAllMocks();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CorrectJob job={JOB} />
    </QueryClientProvider>,
  );
  press("Correct");
});
afterEach(cleanup);

describe("correcting a job of one's own", () => {
  it("starts from what the job says, and closes once that's stored", async () => {
    expect(screen.getByLabelText<HTMLInputElement>("Employer").value).toBe("Kaarnavene Labs");
    expect(screen.getByText("The ad says: “Apply by 17 January 2027.”")).toBeTruthy();
    fill(/^Work mode/, "");
    press("Remove person 1");
    press("Add a person");
    fill("Email of person 1", "ella@kaarnavene.example");
    api.PUT.mockResolvedValue({ data: { id: 5 }, response: new Response() });
    press("Save");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(sent()).toMatchObject({
      title: "Backend Developer",
      location: "Tampere",
      work_mode: null,
      contacts: [{ name: null, role: null, email: "ella@kaarnavene.example", phone: null }],
    });
  });

  it("shows what the API finds wrong on the field", async () => {
    const fields = [{ path: "closes_on", message: "That day can't be right." }];
    api.PUT.mockResolvedValue({
      error: { error: { code: "invalid_input", message: "Check the marked fields.", fields } },
      response: new Response(null, { status: 422 }),
    });
    press("Save");
    expect(await screen.findByText("That day can't be right.")).toBeTruthy();
    expect(screen.getByLabelText(/^Last day to apply/).getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByRole("dialog")).toBeTruthy();
  });

  it("takes no more than four people", () => {
    for (let count = 1; count < 4; count++) press("Add another person");
    expect(screen.queryByRole("button", { name: "Add another person" })).toBeNull();
  });
});

describe("whom to ask", () => {
  it("has an address to write to and a number to call", () => {
    cleanup();
    render(<ContactsCard contacts={[NEEA, { name: null, role: null, email: "jobs@kaarnavene.example", phone: null }]} fromAd />);
    const links = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
    expect(links).toEqual(["tel:+358401234567", "mailto:jobs@kaarnavene.example"]);
  });

  it("isn't there without anyone", () => {
    cleanup();
    expect(render(<ContactsCard contacts={[]} fromAd />).container.innerHTML).toBe("");
  });
});
