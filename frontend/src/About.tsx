import { useState } from "react";

type Health = { version: string; commit: string };

export function About() {
  const [health, setHealth] = useState<Health>();
  const [failed, setFailed] = useState(false);

  async function load() {
    try {
      const response = await fetch("/api/health");
      if (!response.ok) throw new Error(`Status ${response.status}`);
      setHealth(await response.json());
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }

  return (
    <details onToggle={(event) => event.currentTarget.open && load()}>
      <summary>About</summary>
      {health && (
        <p>
          Version {health.version}, commit <code>{health.commit.slice(0, 7)}</code>
        </p>
      )}
      {failed && <p role="alert">Couldn't read the version. Is the server running?</p>}
      <p>personal-assistant is free software under the MIT license.</p>
      <p>
        <a href="/third-party-notices.txt" target="_blank" rel="noreferrer">
          Third-party notices
        </a>
      </p>
    </details>
  );
}
