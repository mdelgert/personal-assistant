import { useEffect, useState } from "react";
import { api } from "./api";
import type { ServerInfo } from "./api-types";

/** Where a browser lands after signing in to an MCP server's account. */
export const isConnecting = () => location.pathname.startsWith("/connected/");

export function Connected() {
  const [address] = useState(location.href);
  const [message, setMessage] = useState("Finishing the sign-in…");
  useEffect(() => {
    // The address holds a one-time code, so it shouldn't stay in the history.
    history.replaceState(null, "", location.pathname);
    api("servers/sign-in", { url: address })
      .then((response) => response.json())
      .then(
        ({ name, state }: ServerInfo) =>
          setMessage(
            state === "ready" ? `You're signed in to ${name}.` : `${name} still doesn't answer.`,
          ),
        (reason: Error) => setMessage(reason.message),
      );
  }, [address]);
  return (
    <p role="status" className="m-auto text-sm">
      {message}{" "}
      <a href="/" className="underline underline-offset-2">
        Back to the assistant
      </a>
    </p>
  );
}
