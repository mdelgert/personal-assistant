import { useCallback, useEffect, useState } from "react";
import { ApiError, api, read } from "./api";
import type { Health } from "./api-types";
import { Connected, isConnecting } from "./Connected";
import { ChatRuntime } from "./chat/runtime";
import { Shell } from "./chat/Shell";
import { SignIn } from "./SignIn";

function useHealth() {
  const [health, setHealth] = useState<Health>();
  useEffect(() => {
    // The rest of the page reports a server that is down.
    read<Health>("health").then(setHealth, () => {});
  }, []);
  return health;
}

/** Staging looks different, so it isn't mistaken for production. */
function StagingBanner({ staging }: { staging: boolean }) {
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
  const health = useHealth();
  const open = health?.sign_in === false;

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
      <StagingBanner staging={health?.environment === "staging"} />
      {open && (
        <p className="border-foreground/10 text-muted-foreground border-b px-4 py-0.5 text-center text-xs">
          No sign-in (dev mode)
        </p>
      )}
      {state === "signed-out" && <SignIn onSignedIn={() => setState("signed-in")} />}
      {state === "signed-in" && isConnecting() && <Connected />}
      {state === "signed-in" && !isConnecting() && (
        <div className="min-h-0 flex-1">
          <ChatRuntime>
            <Shell onSignOut={open ? undefined : signOut} />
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
