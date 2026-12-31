import { type FormEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { NewServer } from "../api-types";

export function AddServer({
  add,
  busy,
}: {
  add: (server: NewServer) => Promise<boolean>;
  busy: boolean;
}) {
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [token, setToken] = useState("");
  const [trusted, setTrusted] = useState(false);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!(await add({ name, url, trusted, token }))) return;
    setName("");
    setUrl("");
    setToken("");
    setTrusted(false);
  };
  return (
    <form onSubmit={submit} aria-label="Add a server" className="flex flex-col gap-2">
      <h3 className="text-[13px] font-medium">Add a server</h3>
      <div className="flex flex-wrap gap-2">
        <Input
          aria-label="Name"
          placeholder="Name, such as calendar"
          title="Up to 20 small letters, digits and hyphens"
          pattern="[a-z0-9\-]{1,20}"
          required
          value={name}
          onChange={(event) => setName(event.target.value)}
          className="w-44"
        />
        <Input
          aria-label="Address"
          type="url"
          placeholder="Web address, ending in /mcp"
          required
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          className="min-w-52 flex-1 basis-72"
        />
        <Input
          aria-label="Access token"
          type="password"
          autoComplete="off"
          placeholder="Access token, if it was given one"
          value={token}
          onChange={(event) => setToken(event.target.value)}
          className="min-w-52 flex-1"
        />
        <Button type="submit" disabled={busy} className="h-9">
          {busy ? "Checking…" : "Add"}
        </Button>
      </div>
      <label className="text-muted-foreground flex items-start gap-2 text-[13px]">
        <input
          type="checkbox"
          checked={trusted}
          onChange={(event) => setTrusted(event.target.checked)}
          className="mt-0.5"
        />
        <span>
          <span className="text-foreground">I trust what this server says about its tools</span>
          <br />
          With this on, tools that the server calls read-only run without asking you, and its other
          tools count as already looked at. With it off, every tool asks until you have looked at
          it.
          <br />
          The risk: the server writes this about itself, and the app can't check it. A careless or
          dishonest server could call a tool read-only that changes, sends or deletes something, and
          it would run without asking. Leave it off unless you run the server or know who does.
        </span>
      </label>
    </form>
  );
}
