import { useCallback, useEffect, useState } from "react";
import { About } from "./About";
import { ApiError, api } from "./api";
import { Chats } from "./Chats";
import { SignIn } from "./SignIn";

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
    <main>
      <header>
        <h1>Personal assistant</h1>
        {state === "signed-in" && (
          <button type="button" onClick={signOut}>
            Sign out
          </button>
        )}
      </header>
      {state === "signed-out" && <SignIn onSignedIn={() => setState("signed-in")} />}
      {state === "signed-in" && <Chats />}
      {typeof state === "object" && (
        <p role="alert">
          {state.error}{" "}
          <button type="button" onClick={check}>
            Try again
          </button>
        </p>
      )}
      <About />
    </main>
  );
}
