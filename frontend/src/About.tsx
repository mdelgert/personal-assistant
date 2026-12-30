import { useEffect, useState } from "react";
import { read } from "./api";
import type { Health } from "./api-types";

export function About() {
  const [health, setHealth] = useState<Health>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    read<Health>("health").then(setHealth, () => setFailed(true));
  }, []);

  return (
    <div className="text-muted-foreground flex flex-col gap-2 text-[13px]">
      {health && (
        <p>
          Version {health.version}, commit{" "}
          <code className="font-mono">{health.commit.slice(0, 7)}</code>
        </p>
      )}
      {failed && <p role="alert">Couldn't read the version. Is the server running?</p>}
      <p>personal-assistant is free software under the MIT license.</p>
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
