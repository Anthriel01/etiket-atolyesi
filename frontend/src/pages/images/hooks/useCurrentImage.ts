import { useEffect, useRef, useState } from "react";
import { recall, remember } from "../data/memory";
import { firstToOpen } from "../model/navigation";
import type { ImageItem } from "../model/types";

const parts = () => location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
const nameInUrl = (projectId: string) => (parts()[1] === projectId ? (parts()[2] ?? null) : null);

/** Which image is open. Kept in the address, so a reload or a link lands on the same image. */
export function useCurrentImage(projectId: string, images: ImageItem[] | null) {
  const [wanted, setWanted] = useState(() => nameInUrl(projectId));

  // Nothing chosen yet, or the file is gone from the folder.
  if (images && !images.some((i) => i.name === wanted)) {
    const start = firstToOpen(images, recall(projectId, "image"));
    if (start !== wanted) setWanted(start);
  }

  const latest = useRef(wanted);
  useEffect(() => {
    latest.current = wanted;
    if (!wanted) return;
    // Delayed: browsers limit how often the address may change, and a held key moves fast.
    const timer = setTimeout(() => {
      remember(projectId, "image", wanted);
      if (parts()[1] === projectId) {
        history.replaceState(null, "", `#/gorsel/${encodeURIComponent(projectId)}/${encodeURIComponent(wanted)}`);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [projectId, wanted]);

  useEffect(() => {
    const follow = () => {
      const name = nameInUrl(projectId);
      if (name) setWanted(name);
    };
    window.addEventListener("hashchange", follow);
    return () => {
      window.removeEventListener("hashchange", follow);
      if (latest.current) remember(projectId, "image", latest.current);
    };
  }, [projectId]);

  return [wanted, setWanted] as const;
}
