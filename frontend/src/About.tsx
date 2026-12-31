import { useEffect, useState } from "react";
import { read } from "./api";
import type { Health, Storage } from "./api-types";

export function About() {
  const [health, setHealth] = useState<Health>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    read<Health>("health").then(setHealth, () => setFailed(true));
  }, []);

  // The version of a build between releases already names its commit.
  const commit = health?.commit.slice(0, 7) ?? "";

  return (
    <div className="text-muted-foreground flex flex-col gap-2 text-[13px]">
      {health && (
        <p>
          <span className="text-foreground">Version {health.version}</span>
          {!health.version.includes(commit) && ` (${commit})`}
        </p>
      )}
      {failed && <p role="alert">Couldn't read the version. Is the server running?</p>}
      <p>
        personal-assistant is free software under the GNU General Public License, version 3. It
        comes with no warranty.
      </p>
      <p>
        <a
          href="https://github.com/mdelgert/personal-assistant"
          target="_blank"
          rel="noreferrer"
          className="text-foreground underline underline-offset-2"
        >
          Source code
        </a>
      </p>
      <p>
        <a
          href="/api/docs"
          target="_blank"
          rel="noreferrer"
          className="text-foreground underline underline-offset-2"
        >
          API documentation
        </a>
      </p>
      <p>
        <a
          href="/third-party-notices.txt"
          target="_blank"
          rel="noreferrer"
          className="text-foreground underline underline-offset-2"
        >
          Third-party notices
        </a>
      </p>
    </div>
  );
}

/** The same in Settings, with what only the owner may see. */
export function AboutForOwner() {
  const [database, setDatabase] = useState<string>();

  useEffect(() => {
    read<Storage>("storage").then(
      (storage) => setDatabase(storage.database),
      () => {}, // About itself says so if the server can't be reached.
    );
  }, []);

  return (
    <div className="flex flex-col gap-4">
      <About />
      {database && (
        <p className="text-muted-foreground text-[13px]">
          <span className="text-foreground">Database: {database}</span>. It can only be changed
          while the app is stopped.{" "}
          <a
            href="https://github.com/mdelgert/personal-assistant/blob/main/docs/EXTERNAL_DATABASE.md"
            target="_blank"
            rel="noreferrer"
            className="text-foreground underline underline-offset-2"
          >
            How to change it
          </a>
        </p>
      )}
    </div>
  );
}
