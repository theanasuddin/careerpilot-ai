import { describe, expect, it } from "vitest";

import { parsePreference, resolveTheme, THEME_SCRIPT } from "./theme";

describe("theme", () => {
  it("treats anything unknown as the system setting", () => {
    expect(parsePreference("dark")).toBe("dark");
    expect(parsePreference("light")).toBe("light");
    expect(parsePreference("blue")).toBe("system");
    expect(parsePreference(null)).toBe("system");
  });

  it("follows the device when set to system", () => {
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
    expect(resolveTheme("light", true)).toBe("light");
  });

  it("applies the saved theme from the inline script", () => {
    localStorage.setItem("theme", "dark");
    window.matchMedia = () => ({ matches: false }) as MediaQueryList;

    new Function(THEME_SCRIPT)();

    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(document.documentElement.classList.contains("light")).toBe(false);
  });
});
