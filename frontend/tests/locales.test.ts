import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import bn from "../locales/bn.json";
import en from "../locales/en.json";

function keys(node: object, prefix = ""): string[] {
  return Object.entries(node).flatMap(([key, value]) =>
    typeof value === "object" && value !== null ? keys(value, `${prefix}${key}.`) : [`${prefix}${key}`]);
}

function sources(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) return sources(path);
    return /\.tsx?$/.test(entry.name) ? [readFileSync(path, "utf8")] : [];
  });
}

/** Every quoted `section.key` whose section exists in a locale file. */
const sections = new Set([...Object.keys(bn), ...Object.keys(en)]);
const used = new Set(
  ["app", "components", "lib"]
    .flatMap((directory) => sources(join(__dirname, "..", directory)))
    .flatMap((source) => [...source.matchAll(/"([a-z_]+)\.([A-Za-z0-9_-]+)"/g)])
    .filter((match) => sections.has(match[1]))
    .map((match) => `${match[1]}.${match[2]}`)
);

describe("locale files", () => {
  it("finds the keys the interface uses", () => {
    expect(used.size).toBeGreaterThan(150);
    expect(used.has("fees.title")).toBe(true);
  });

  it.each([["bn", bn], ["en", en]] as const)("%s has every string the interface uses", (_name, messages) => {
    const available = new Set(keys(messages));
    expect([...used].filter((key) => !available.has(key))).toEqual([]);
  });
});
