import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobSummary } from "@/lib/api/client";

import { SendIt } from "./send-it";

const mutate = vi.fn();
vi.mock("@/lib/api/applications", () => ({ useMoveJob: () => ({ mutate, isPending: false, error: null }) }));

beforeEach(() => void mutate.mockReset());
afterEach(cleanup);

const job = (stage: string | null) =>
  ({ id: 1, pasted: false, application: stage && { id: "a", stage } }) as unknown as JobSummary;
const link = () => screen.queryByRole("link", { name: /^Apply on the employer's site/ });
const question = () => screen.queryByText("Have you sent your application?");

describe("SendIt", () => {
  it("asks whether they applied once they've opened the form", () => {
    render(<SendIt job={job(null)} applyUrl="https://example.com/apply" />);
    expect(question()).toBeNull();
    fireEvent.click(link()!);
    fireEvent.click(screen.getByRole("button", { name: "Yes, I applied" }));
    expect(mutate).toHaveBeenCalledExactlyOnceWith("applied");
    fireEvent.click(screen.getByRole("button", { name: "Not yet" }));
    expect(question()).toBeNull();
  });

  it("stops asking once the job has moved on", () => {
    const { rerender } = render(<SendIt job={job("saved")} applyUrl="https://example.com/apply" />);
    fireEvent.click(link()!);
    expect(question()).toBeTruthy();
    rerender(<SendIt job={job("applied")} applyUrl="https://example.com/apply" />);
    expect(question()).toBeNull();
    expect(link()).toBeNull();
  });

  it("has no link when there's nowhere to send it", () => {
    render(<SendIt job={job("saved")} applyUrl={null}>See the ad</SendIt>);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("See the ad")).toBeTruthy();
  });
});
