const KEY = "personal-assistant";

/** Choices that stay in this browser. The server never sees them until they are used. */
export type Preferences = {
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

export function prefer(next: Preferences) {
  localStorage.setItem(KEY, JSON.stringify({ ...preferences(), ...next }));
}
