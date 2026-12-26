import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DocumentSummary, FullProfile } from "@/lib/api/client";

import { DocumentsView } from "./documents-view";

const data = vi.hoisted(() => ({ profile: {} as unknown, items: [] as unknown[] }));
const action = vi.hoisted(() => () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), usePathname: () => "/documents" }));
vi.mock("@/components/demo/demo-or", () => ({ DemoOr: ({ children }: { children: unknown }) => children }));
vi.mock("./cv-list", () => ({ CvList: () => <h2>CVs from your profile</h2> }));
vi.mock("./letter-list", () => ({ LetterList: () => <h2>Your letters and answers</h2> }));
vi.mock("@/components/attachments/attachments-section", () => ({
  AttachmentsSection: () => <h2>Certificates, diplomas and more</h2>,
}));
vi.mock("@/lib/api/queries", () => ({
  useProfile: () => ({ data: data.profile }),
  useDocuments: () => ({ data: { items: data.items } }),
  useDeleteDocument: action,
  useDownloadDocument: action,
  useUploadDocument: action,
}));

const FILE = {
  id: "a", file_name: "cv.pdf", status: "ready", pages: 1, size_bytes: 2048, created_at: "2026-12-20T08:00:00Z",
  applied_at: "2026-12-20T08:05:00Z",
} as DocumentSummary;

function headings(profile: Partial<FullProfile>, items: DocumentSummary[]) {
  Object.assign(data, { profile: { items: [], skills: [], ...profile }, items });
  render(<DocumentsView />);
  return screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
}

afterEach(cleanup);

describe("DocumentsView", () => {
  it("begins with the upload for someone new", () => {
    expect(headings({}, [])).toEqual([
      "Upload your CV", "CVs from your profile", "Your letters and answers", "Certificates, diplomas and more",
    ]);
    cleanup();
    // It has been read, and nobody has saved it to the profile yet.
    const read = { ...FILE, applied_at: null };
    expect(headings({}, [read]).slice(0, 2)).toEqual(["Upload your CV", "CVs you uploaded"]);
  });

  it("begins with what Landswell makes once there's a profile", () => {
    const skills = [{ name: "Python" }] as FullProfile["skills"];
    expect(headings({ skills }, [FILE])).toEqual([
      "CVs from your profile", "Your letters and answers", "Certificates, diplomas and more", "CVs you uploaded",
      "Upload a newer CV",
    ]);
    cleanup();
    expect(headings({ skills }, []).at(-1)).toBe("Upload a newer CV");
  });
});
