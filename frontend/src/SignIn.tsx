import { type FormEvent, useState } from "react";
import { ApiError, api } from "./api";

export function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = new FormData(event.currentTarget).get("password");
    setBusy(true);
    setError("");
    try {
      await api("sign-in", { password });
      onSignedIn();
    } catch (reason) {
      const tooMany = reason instanceof ApiError && reason.status === 429;
      setError(tooMany ? "Too many attempts. Wait 30 seconds." : (reason as Error).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <label>
        Password
        <input name="password" type="password" autoComplete="current-password" required />
      </label>
      <button type="submit" disabled={busy}>
        Sign in
      </button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
