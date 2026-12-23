import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const assign = vi.fn();
const sayGoodbye = vi.fn();
vi.mock("@/lib/auth", () => ({ sayGoodbye }));

/** A page that has just loaded, with its own memory. */
async function freshPage() {
  vi.resetModules();
  const { ApiError } = await import("@/lib/api/errors");
  const { startLeaving } = await import("./leaving");
  const { leaveWhenOver } = await import("./session-end");
  const fail = (code: string, status = 401) => leaveWhenOver(new ApiError(status, code, ""));
  return { fail, leaveWhenOver, startLeaving };
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("location", { assign, pathname: "/jobs", search: "?q=python" });
});
afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "cp-demo=; max-age=0; path=/";
});

describe("leaveWhenOver", () => {
  it("leads to the sign-in page and back", async () => {
    const { fail } = await freshPage();
    fail("session_expired");
    fail("session_expired");
    expect(assign).toHaveBeenCalledExactlyOnceWith("/sign-in?next=%2Fjobs%3Fq%3Dpython&reason=expired");
  });

  it("stays with the demo when all requests fail at once", async () => {
    document.cookie = "cp-demo=demo_abc; path=/";
    const { fail } = await freshPage();
    fail("demo_over");
    fail("demo_over");
    expect(assign).toHaveBeenCalledExactlyOnceWith("/demo?over=1");
  });

  it("says goodbye when the account is gone", async () => {
    const { fail } = await freshPage();
    fail("account_deleted");
    fail("account_deleted");
    expect(sayGoodbye).toHaveBeenCalledOnce();
    expect(assign).not.toHaveBeenCalled();
  });

  it("does it again for someone who came back", async () => {
    const { fail } = await freshPage();
    fail("session_expired");
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
    fail("session_expired");
    expect(assign).toHaveBeenCalledTimes(2);
  });

  it("stays out of it when they're leaving already", async () => {
    const { fail, startLeaving } = await freshPage();
    startLeaving();
    fail("demo_over");
    expect(assign).not.toHaveBeenCalled();
  });

  it("leaves other problems alone", async () => {
    const { fail, leaveWhenOver } = await freshPage();
    fail("demo", 403);
    leaveWhenOver(new Error("something else"));
    expect(assign).not.toHaveBeenCalled();
  });
});
