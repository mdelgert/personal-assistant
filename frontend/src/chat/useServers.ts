import { useCallback, useEffect, useState } from "react";
import { api, read } from "../api";
import type { NewServer, ServerInfo, SignInAddress } from "../api-types";

const path = (name: string, action = "") => `servers/${encodeURIComponent(name)}${action}`;

/** `changed` runs after each change, because a server's tools come and go with it. */
export function useServers(changed: () => Promise<void>) {
  const [servers, setServers] = useState<ServerInfo[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const reload = useCallback(
    () =>
      read<ServerInfo[]>("servers").then(setServers, (reason: Error) => setError(reason.message)),
    [],
  );
  useEffect(() => {
    reload();
  }, [reload]);
  /** Whether it worked. */
  const change = async (request: Promise<unknown>) => {
    setError("");
    setBusy(true);
    const worked = await request.then(
      () => true,
      (reason: Error) => {
        setError(reason.message);
        return false;
      },
    );
    await Promise.all([reload(), changed()]);
    setBusy(false);
    return worked;
  };
  return {
    servers,
    error,
    busy,
    add: (server: NewServer) => change(api("servers", server)),
    /** Leaves the page, for the service that knows the owner's account. */
    signIn: (name: string) =>
      change(
        api(path(name, "/sign-in"), {})
          .then((response) => response.json())
          .then(({ url }: SignInAddress) => location.assign(url)),
      ),
    check: (name: string) => change(api(path(name, "/check"), {})),
    turn: (name: string, on: boolean) => change(api(path(name, "/switch"), { on }, "PUT")),
    remove: (name: string) => change(api(path(name), undefined, "DELETE")),
  };
}
