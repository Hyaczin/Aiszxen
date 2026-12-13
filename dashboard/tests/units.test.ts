import { describe, expect, it } from "vitest";
import { bytes, list, time } from "../src/format";
import { bySeverity, fileCount, readFilters, writeFilters } from "../src/pages/results";
import { parse, paths } from "../src/router";

describe("router", () => {
  it.each(["10.10.11.42", "10.0.0.0/24", "::1", "a b%2Fc?d#e", "ünï.example"])("round-trips %s", (target) => {
    expect(parse(paths.results("s/1", target))).toEqual({ page: "results", slug: "s/1", target });
  });
});

describe("results", () => {
  it("round-trips filters through the URL", () => {
    const search = "?severity=high&severity=low&confidence=high&classification=confirmed_observation&q=a+b";
    expect(writeFilters(readFilters(search))).toBe(search);
    expect(writeFilters(readFilters("?finding=F-1"))).toBe("");
  });
  it("orders by severity, then confidence, unknown last", () => {
    const f = (id: string, severity?: string, confidence?: string) => ({ id, severity, confidence });
    const groups = bySeverity([f("1", "odd"), f("2", "info"), f("3", "critical", "low"), f("4", "critical", "high"), f("5", "critical")]);
    expect(groups.map(([s, fs]) => [s, fs.map((x) => x.id)])).toEqual([["critical", ["4", "3", "5"]], ["info", ["2"]], ["odd", ["1"]]]);
  });
  it("counts files without guessing", () => {
    expect(fileCount({ id: "a" })).toBe("No evidence attached");
    expect(fileCount({ id: "a", evidence: [{ run_id: "r" }] })).toBe("Number of raw files not supplied");
    expect(fileCount({ id: "a", evidence: [{ file_count: 1 }, { file_count: 2 }] })).toBe("3 raw files");
  });
});

it("formats values without hiding odd ones", () => {
  expect(time("2026-12-11T20:14:03Z")).toBe("2026-12-11 20:14 UTC");
  expect(time("later")).toBe("later");
  expect(bytes(2048)).toBe("2.0 KB");
  expect(list({ a: 1 } as never)).toEqual([]);
  expect(list([null, 1] as never)).toEqual([1]);
});
