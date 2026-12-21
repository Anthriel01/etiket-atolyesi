import type { Group } from "./types";

/** What a letter does before a group takes it over. */
const BUILT_IN: Record<string, string> = {
  a: "önceki görsele gitmek için ← tuşunu kullan",
  d: "sonraki görsele gitmek için → tuşunu kullan",
  c: "önceki kutuları kopyalamak için üstteki düğmeyi kullan",
  v: "araları doldurmak için üstteki düğmeyi kullan",
  g: "yeni grup için ad kutusuna tıkla",
  l: "liste için üstteki düğmeyi kullan",
  t: "tamam işareti için sağ alttaki düğmeyi kullan",
  f: "ekrana sığdırmak için üstteki düğmeyi kullan",
  z: "kutuya yakınlaşmak için tekerleği kullan",
};

/** The letter or digit of a key press, or null. Turkish lower case, so I gives ı and İ gives i. */
export function letterOf(key: string): string | null {
  const letter = key.toLocaleLowerCase("tr");
  return /^[\p{L}\p{N}]$/u.test(letter) ? letter : null;
}

export const keyLabel = (key: string) => key.toLocaleUpperCase("tr");

export const groupForKey = (groups: Group[], key: string) => {
  const letter = letterOf(key);
  return letter ? groups.find((g) => g.key === letter) : undefined;
};

/** Told once when an assigned key hides something else. */
export function takenOver(key: string, groups: Group[]): string | null {
  if (BUILT_IN[key]) return `Artık ${BUILT_IN[key]}.`;
  const other = groups[Number(key) - 1];
  return other ? `Artık ${other.name} grubunu seçmek için adına tıkla.` : null;
}
