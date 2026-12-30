import { type FormEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { About } from "./About";
import { ApiError, api } from "./api";

export function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [about, setAbout] = useState(false);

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
    <div className="m-auto flex w-full max-w-xs flex-col gap-8 p-4">
      <h1 className="font-display tracking-section text-center text-[1.5rem] leading-snug font-[550]">
        Personal assistant
      </h1>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <div className="flex flex-col gap-1.5 text-[13px]">
          <label htmlFor="password">Password</label>
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
          />
        </div>
        <Button type="submit" disabled={busy}>
          Sign in
        </Button>
        {error && (
          <p role="alert" className="text-destructive text-[13px]">
            {error}
          </p>
        )}
      </form>
      <details
        onToggle={(event) => setAbout(event.currentTarget.open)}
        className="text-muted-foreground text-[13px]"
      >
        <summary className="cursor-pointer">About</summary>
        <div className="mt-2">{about && <About />}</div>
      </details>
    </div>
  );
}
