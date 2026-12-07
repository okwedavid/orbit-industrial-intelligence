import { describe, expect, it } from "vitest";
import { fmt } from "./api";

describe("formatting helpers", () => {
  it("formats numbers with thousands separators", () => {
    expect(fmt.n(58464)).toBe("58,464");
    expect(fmt.n(null)).toBe("—");
    expect(fmt.n(1.2345, 2)).toBe("1.23");
  });

  it("renders an em dash for missing values rather than 'null'", () => {
    expect(fmt.date(null)).toBe("—");
    expect(fmt.date(undefined)).toBe("—");
  });

  it("formats percentages defensively", () => {
    expect(fmt.pct(0.9051, 1)).toBe("90.5%");
    expect(fmt.pct(null)).toBe("—");
  });

  it("formats datetimes with day, month, hour and minute", () => {
    const iso = "2026-12-06T13:45:00Z";
    const out = fmt.datetime(iso);
    expect(out).toMatch(/Dec/);
    expect(out).toMatch(/2026|06/);
  });

  it("never returns the literal string undefined", () => {
    const probes = [fmt.n(undefined), fmt.date(null), fmt.pct(null), fmt.datetime(undefined)];
    for (const p of probes) expect(p).not.toContain("undefined");
  });
});
