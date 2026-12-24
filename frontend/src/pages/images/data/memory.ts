/** Small per-project conveniences kept in the browser. Losing them costs nothing. */
export type Remembered = "group" | "image" | "list" | "sizes";

const key = (projectId: string, what: Remembered) => `etiket.gorsel.${projectId}.${what}`;

export function recall(projectId: string, what: Remembered): string | null {
  try {
    return localStorage.getItem(key(projectId, what));
  } catch {
    return null;
  }
}

export function remember(projectId: string, what: Remembered, value: string) {
  try {
    localStorage.setItem(key(projectId, what), value);
  } catch {
    /* private mode or full storage */
  }
}
