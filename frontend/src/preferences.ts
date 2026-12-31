import type { Tuning } from "./api-types";

const KEY = "personal-assistant";

/** Choices that stay in this browser. The server never sees them until they are used. */
export type Preferences = {
  /** What the owner changed about voice. The server has the defaults: see tuning.py. */
  tuning?: Partial<Tuning>;
  /** From before `tuning`. */
  voice?: string;
  /** A new chat starts with a voice conversation, listening. */
  startWithVoice?: boolean;
};

export function preferences(): Preferences {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}");
  } catch {
    return {};
  }
}

export function tuning(): Partial<Tuning> {
  const { tuning, voice } = preferences();
  return tuning ?? (voice ? { voice } : {});
}

export function prefer(next: Preferences) {
  localStorage.setItem(KEY, JSON.stringify({ ...preferences(), ...next }));
}
