import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, CvForJob } from "@/lib/api/client";
import { aProfile, aSkill } from "@/lib/profile.fixture";

import { CvView } from "./cv-view";

const { api, said } = vi.hoisted(() => ({
  api: { GET: vi.fn(), PUT: vi.fn() },
  said: { cv: {} as Partial<CvForJob> },
}));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
vi.mock("@/lib/api/cvs", () => ({
  useCv: () => ({ data: said.cv }),
  useCvLength: () => ({ data: undefined }),
  useDownloadCv: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}));
const application = { id: "a", job: { title: "Data engineer", company: { name: "Tulva" } } } as ApplicationDetail;
vi.mock("@/lib/api/applications", () => ({ useApplication: () => ({ data: application }) }));
vi.mock("@/lib/api/queries", () => ({
  useMe: () => ({ data: { profile: { full_name: "Aino Lumme" } } }),
  profileChanged: vi.fn(),
}));
vi.mock("@/lib/api/noticed", () => ({ useNotices: () => ({ data: { notices: [] } }) }));
vi.mock("./cv-sheet", () => ({ CvSheet: () => null }));
vi.mock("./suggestions-card", () => ({ SuggestionsCard: () => null }));

const says = (data: unknown) => Promise.resolve({ data, response: { ok: true, status: 200 } });
const view = (client: QueryClient) => (
  <QueryClientProvider client={client}>
    <CvView applicationId="a" />
  </QueryClientProvider>
);

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

describe("what the profile doesn't show", () => {
  it("can be added from here, one of several where the ad would take either", async () => {
    said.cv = { status: "ready", open: 0, accepted: 0, gaps: [["Apache Kafka", "RabbitMQ"], ["Data quality"]] };
    const client = new QueryClient();
    const { rerender } = render(view(client));
    const card = within(screen.getByRole("region", { name: "What your profile doesn't show" }));
    expect(card.getAllByRole("listitem").map((each) => each.textContent)).toEqual(["Apache KafkaorRabbitMQ", "Data quality"]);
    api.GET.mockReturnValue(says(aProfile()));
    api.PUT.mockReturnValue(says(aProfile({ skills: [aSkill("Python"), aSkill("SQL"), aSkill("RabbitMQ")] })));
    fireEvent.click(card.getByRole("button", { name: "Add RabbitMQ to your profile" }));
    expect(await screen.findByText("RabbitMQ is on your profile now.")).toBeTruthy();
    expect(api.PUT.mock.calls).toEqual([["/profile/skills", { body: { skills: ["Python", "SQL", "RabbitMQ"] } }]]);

    // When that was the last one, the card goes. The note stays, to take it back.
    said.cv = { ...said.cv, gaps: [] };
    rerender(view(client));
    expect(screen.queryByRole("region", { name: "What your profile doesn't show" })).toBeNull();
    expect(screen.getByRole("button", { name: "Undo" })).toBeTruthy();
  });

  it("isn't there when nothing is missing", () => {
    said.cv = { status: "ready", open: 0, accepted: 0, gaps: [] };
    render(view(new QueryClient()));
    expect(screen.queryByRole("region", { name: "What your profile doesn't show" })).toBeNull();
  });
});
