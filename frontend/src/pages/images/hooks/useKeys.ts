import { useEffect, useRef, useState } from "react";

const isTyping = (t: EventTarget | null) =>
  t instanceof HTMLElement && (t.isContentEditable || t.matches("input, textarea, select"));

/** A button reached with Tab keeps Enter and Space for itself. */
export const onFocusedControl = (e: KeyboardEvent) =>
  e.target instanceof HTMLElement && e.target.closest("button, a") !== null && e.target.matches(":focus-visible");

const blocked = (e: KeyboardEvent) => isTyping(e.target) || document.querySelector("dialog[open]") !== null;

/** Page shortcuts, silent while typing or while a dialog is open. Return true when the key was used. */
export function useKeys(handle: (e: KeyboardEvent, key: string) => boolean) {
  const latest = useRef(handle);
  useEffect(() => {
    latest.current = handle;
  });
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.altKey || e.isComposing || blocked(e)) return;
      if (latest.current(e, e.key.toLowerCase())) e.preventDefault();
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  }, []);
}

export function useSpaceHeld(): boolean {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.code !== "Space" || blocked(e) || onFocusedControl(e)) return;
      e.preventDefault();
      setHeld(true);
    };
    const up = (e: KeyboardEvent) => e.code === "Space" && setHeld(false);
    const drop = () => setHeld(false);
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    window.addEventListener("blur", drop);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      window.removeEventListener("blur", drop);
    };
  }, []);
  return held;
}
