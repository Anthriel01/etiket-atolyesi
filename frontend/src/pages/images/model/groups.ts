import type { Group } from "./types";

/** Chosen to stay apart from each other on sky, soil and foliage. */
export const COLORS = [
  "#ff5d4d", "#35c4f0", "#ffd23f", "#b98cff", "#57d977", "#ff9a3c",
  "#ff7ac6", "#3fe0c5", "#6f9bff", "#c8e04a", "#f2f0e8", "#c98a5b",
];

export const nextColor = (groups: Group[]) =>
  COLORS.find((c) => !groups.some((g) => g.color.toLowerCase() === c)) ?? COLORS[groups.length % COLORS.length];

const same = (a: string, b: string) => a.trim().toLocaleLowerCase("tr") === b.trim().toLocaleLowerCase("tr");

export const findByName = (groups: Group[], name: string) => groups.find((g) => same(g.name, name));

/** Black or white text, whichever reads better on the group colour. */
export function inkOn(color: string): string {
  const n = parseInt(color.slice(1), 16);
  const light = 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255);
  return light > 120 ? "#000" : "#fff";
}

export const UNKNOWN: Group = { id: "", name: "Grupsuz", color: "#97928a", key: "", w: null, h: null };

export const groupOf = (groups: Group[], id: string) => groups.find((g) => g.id === id) ?? UNKNOWN;
