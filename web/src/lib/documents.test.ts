import { describe, expect, it } from "vitest";

import { clockLabel, fileProblem, fileSize, standing } from "./documents";

describe("choosing a CV", () => {
  it("takes PDF and Word files up to 4 MB", () => {
    expect(fileProblem({ name: "CV.PDF", size: 200_000 })).toBeNull();
    expect(fileProblem({ name: "my.cv.docx", size: 4_000_000 })).toBeNull();
  });

  it("says why a file can't be used", () => {
    expect(fileProblem({ name: "cv.doc", size: 10 })).toContain("old Word format");
    expect(fileProblem({ name: "cv.pages", size: 10 })).toContain("PDF or a Word file");
    expect(fileProblem({ name: "cv", size: 10 })).toContain("PDF or a Word file");
    expect(fileProblem({ name: "cv.pdf", size: 4_000_001 })).toContain("over 4 MB");
    expect(fileProblem({ name: "cv.pdf", size: 0 })).toContain("empty");
  });

  it("shows sizes people recognise", () => {
    expect(fileSize(300)).toBe("1 KB");
    expect(fileSize(143_200)).toBe("143 KB");
    expect(fileSize(1_250_000)).toBe("1.3 MB");
  });
});

describe("where a CV stands", () => {
  it("tells a draft from a profile", () => {
    expect(standing({ status: "ready", applied_at: null }).label).toBe("Ready for you to check");
    expect(standing({ status: "ready", applied_at: "2026-12-22T10:00:00Z" }).tone).toBe("success");
  });

  it("gives the time of the next try", () => {
    const now = new Date(2026, 11, 22, 14, 0);
    expect(clockLabel(new Date(2026, 11, 22, 14, 5).toISOString(), now)).toBe("14:05");
    expect(clockLabel(new Date(2026, 11, 23, 2, 0).toISOString(), now)).toBe("02:00 tomorrow");
  });
});
