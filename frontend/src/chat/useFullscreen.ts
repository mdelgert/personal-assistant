import { useSyncExternalStore } from "react";

function subscribe(listener: () => void) {
  document.addEventListener("fullscreenchange", listener);
  return () => document.removeEventListener("fullscreenchange", listener);
}

/** The demo fills its page. This page is already full, so it fills the screen instead. */
export function useFullscreen() {
  const expanded = useSyncExternalStore(subscribe, () => document.fullscreenElement !== null);
  const toggle = () =>
    void (expanded ? document.exitFullscreen() : document.documentElement.requestFullscreen());
  return { expanded, toggle };
}
