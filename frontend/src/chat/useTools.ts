import { useCallback, useEffect, useState } from "react";
import { api, read } from "../api";
import type { Setting, ToolInfo } from "../api-types";

export const SETTINGS: Record<Setting, string> = {
  always_allow: "Always allow",
  needs_approval: "Needs approval",
  always_ask: "Always ask",
  blocked: "Blocked",
};

export const readTools = () => read<ToolInfo[]>("tools");

/** The server refuses if the tool or its setting isn't what `tool` says it was. */
export const chooseSetting = (
  tool: Pick<ToolInfo, "server" | "name" | "fingerprint" | "setting">,
  setting: Setting,
) =>
  api(
    "tools",
    {
      server: tool.server,
      name: tool.name,
      fingerprint: tool.fingerprint,
      was: tool.setting,
      setting,
    },
    "PUT",
  );

export function useTools() {
  const [tools, setTools] = useState<ToolInfo[]>();
  const [error, setError] = useState("");
  const reload = useCallback(
    () => readTools().then(setTools, (reason: Error) => setError(reason.message)),
    [],
  );
  useEffect(() => {
    reload();
  }, [reload]);
  const choose = async (tool: ToolInfo, setting: Setting) => {
    setError("");
    await chooseSetting(tool, setting).catch((reason: Error) => setError(reason.message));
    await reload();
  };
  return { tools, error, choose, reload };
}
