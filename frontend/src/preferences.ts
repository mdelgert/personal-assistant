const KEY = "personal-assistant";

/** Choices that stay in this browser. The server never sees them until they are used. */
export type Preferences = { voice?: string };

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
