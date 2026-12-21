import { useSyncExternalStore } from "react";

/** Hash routing: "#/ses/ab12" -> ["ses", "ab12"]. */
export function useRoute(): string[] {
  const hash = useSyncExternalStore(
    (notify) => {
      window.addEventListener("hashchange", notify);
      return () => window.removeEventListener("hashchange", notify);
    },
    () => window.location.hash,
  );
  return hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
}

export const go = (...parts: string[]) => {
  window.location.hash = `/${parts.map(encodeURIComponent).join("/")}`;
};
