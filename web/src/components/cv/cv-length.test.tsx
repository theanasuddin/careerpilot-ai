import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, CvForJob } from "@/lib/api/client";

import { CvCard } from "./cv-card";
import { CvView } from "./cv-view";

const said: { cv: Partial<CvForJob>; length?: { pages: number; at_most: number | null } } = { cv: {} };
const useCvLength = vi.fn<(id: string, finished: boolean) => { data?: typeof said.length }>();
vi.mock("@/lib/api/cvs", () => ({
  useCv: () => ({ data: said.cv }),
  useCvLength: (id: string, finished: boolean) => useCvLength(id, finished),
  useDownloadCv: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}));
const application = { id: "a", job: { title: "Data engineer", company: { name: "Tulva" } } } as ApplicationDetail;
vi.mock("@/lib/api/applications", () => ({ useApplication: () => ({ data: application }) }));
vi.mock("@/lib/api/queries", () => ({ useMe: () => ({ data: { profile: { full_name: "Mira Lind" } } }) }));
vi.mock("@/lib/api/noticed", () => ({ useNotices: () => ({ data: { notices: [] } }) }));
vi.mock("@/lib/api/undo", () => ({ useAddSkills: () => ({}), useUndoOnProfile: () => ({}) }));
vi.mock("./cv-sheet", () => ({ CvSheet: () => null }));
vi.mock("./suggestions-card", () => ({ SuggestionsCard: () => null }));

beforeEach(() => {
  said.cv = { status: "ready", open: 0, accepted: 2, gaps: [] };
  said.length = undefined;
  useCvLength.mockReset();
  useCvLength.mockImplementation(() => ({ data: said.length }));
});
afterEach(cleanup);

describe("how long a CV is", () => {
  it("shows on the page of the application, once it's finished and set in type", () => {
    const { rerender } = render(<CvCard application={application} />);
    expect(screen.getByText("Ready with 2 changes for this job.")).toBeTruthy();
    said.length = { pages: 1, at_most: null };
    rerender(<CvCard application={application} />);
    expect(screen.getByText("Ready with 2 changes for this job, on one page.")).toBeTruthy();
    expect(useCvLength).toHaveBeenLastCalledWith("a", true);
    said.cv = { ...said.cv, open: 1 };
    rerender(<CvCard application={application} />);
    expect(useCvLength).toHaveBeenLastCalledWith("a", false);
  });

  it("shows next to the files, with a word when it's longer than they want", () => {
    said.length = { pages: 2, at_most: 2 };
    const { rerender } = render(<CvView applicationId="a" />);
    expect(screen.getByText(/It takes two pages\.$/)).toBeTruthy();
    expect(screen.queryByText(/doesn't fit/)).toBeNull();
    said.length = { pages: 2, at_most: 1 };
    rerender(<CvView applicationId="a" />);
    expect(screen.getByText(/^You want one page at most, and it doesn't fit\./)).toBeTruthy();
  });
});
