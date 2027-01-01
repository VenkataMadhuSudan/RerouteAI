import { describe, expect, it } from "vitest";
import { formatMinorCurrency, formatMinutesToTime, majorToMinorUnits } from "@/lib/currency";

describe("currency and time helpers", () => {
  it("converts major currency strings to exact integer minor units", () => {
    expect(majorToMinorUnits("37500")).toBe(3750000);
    expect(majorToMinorUnits("125.50")).toBe(12550);
    expect(majorToMinorUnits("0")).toBe(0);
    expect(() => majorToMinorUnits("-100")).toThrow();
    expect(() => majorToMinorUnits("abc")).toThrow();
  });

  it("formats minor units and minutes to readable strings", () => {
    expect(formatMinorCurrency(3750000, "INR")).toContain("37,500");
    expect(formatMinutesToTime(540)).toBe("9:00 AM");
    expect(formatMinutesToTime(810)).toBe("1:30 PM");
  });
});
