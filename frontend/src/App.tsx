import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "./api";
import type { Health } from "./api-types";
import { Connected, isConnecting } from "./Connected";
import { ChatRuntime } from "./chat/runtime";
import { Shell } from "./chat/Shell";
import { SignIn } from "./SignIn";

/** Staging looks different, so it isn't mistaken for production. */
function StagingBanner() {
  const [staging, setStaging] = useState(false);
  useEffect(() => {
    api("health")
      .then((response) => response.json())
      .then((health: Health) => setStaging(health.environment === "staging"))
      .catch(() => {}); // The rest of the page reports a server that is down.
  }, []);
  useEffect(() => {
    if (!staging) return;
    document.title = "STAGING: Personal assistant";
    document.querySelector("link[rel=icon]")?.setAttribute("href", "/icon-staging.svg");
  }, [staging]);
  return (
    staging && (
      <p className="bg-[#c2410c] px-4 py-0.5 text-center text-sm font-semibold text-white">
        STAGING: test copy, data may be deleted
      </p>
    )
  );
}

type State = "loading" | "signed-in" | "signed-out" | { error: string };

export function App() {
  const [state, setState] = useState<State>("loading");

  const check = useCallback(async () => {
    try {
      await api("session");
      setState("signed-in");
    } catch (reason) {
      const signedOut = reason instanceof ApiError && reason.status === 401;
      setState(signedOut ? "signed-out" : { error: (reason as Error).message });
    }
  }, []);

  useEffect(() => {
    check();
  }, [check]);

  async function signOut() {
    try {
      await api("sign-out", {});
      setState("signed-out");
    } catch {
      // Already signed out, or the server is down: ask it which.
      await check();
    }
  }

  return (
    <main className="flex h-dvh flex-col">
      <StagingBanner />
      {state === "signed-out" && <SignIn onSignedIn={() => setState("signed-in")} />}
      {state === "signed-in" && isConnecting() && <Connected />}
      {state === "signed-in" && !isConnecting() && (
        <div className="min-h-0 flex-1">
          <ChatRuntime>
            <Shell onSignOut={signOut} />
          </ChatRuntime>
        </div>
      )}
      {typeof state === "object" && (
        <p role="alert" className="m-auto text-sm">
          {state.error}{" "}
          <button type="button" onClick={check} className="underline underline-offset-2">
            Try again
          </button>
        </p>
      )}
    </main>
  );
}
