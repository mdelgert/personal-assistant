import { Switch } from "@/components/ui/switch";
import type { ServerState, Setting, ToolInfo } from "../api-types";
import { AddServer } from "./AddServer";
import { useServers } from "./useServers";
import { SETTINGS, useTools } from "./useTools";

const badgeClass = "rounded-sm border px-1 py-px text-[11px]";

const LOCKS = {
  ask: "Locked on the server: always asks",
  block: "Locked on the server: blocked",
};

function Row({
  tool,
  choose,
}: {
  tool: ToolInfo;
  choose: (tool: ToolInfo, setting: Setting) => void;
}) {
  return (
    <li className="border-foreground/10 flex flex-wrap items-center gap-x-3 gap-y-1 border-t py-2">
      <div className="min-w-40 flex-1">
        <p className="flex flex-wrap items-center gap-1.5 text-[13px]">
          {tool.title}
          {!tool.reviewed && (
            <span className={`${badgeClass} border-amber-500/50 text-amber-500`}>Unreviewed</span>
          )}
          {tool.lock && (
            <span className={`${badgeClass} border-foreground/20 text-muted-foreground`}>
              {LOCKS[tool.lock]}
            </span>
          )}
        </p>
        <p className="text-muted-foreground text-xs">{tool.description}</p>
      </div>
      {!tool.reviewed && (
        <button
          type="button"
          onClick={() => choose(tool, tool.setting)}
          className="text-muted-foreground hover:text-foreground text-xs underline underline-offset-2"
        >
          Mark {tool.title} as reviewed
        </button>
      )}
      <select
        aria-label={`Setting for ${tool.title}`}
        value={tool.setting}
        onChange={(event) => choose(tool, event.target.value as Setting)}
        className="border-foreground/10 bg-background rounded-control h-8 border px-2 text-[13px]"
      >
        {Object.entries(SETTINGS).map(([setting, label]) => (
          <option key={setting} value={setting}>
            {label}
          </option>
        ))}
      </select>
    </li>
  );
}

const PROBLEMS: Record<ServerState, string> = {
  ready: "",
  failing: "This server isn't answering, or refuses its token.",
  sign_in: "This server needs you to sign in.",
  off: "",
};

const actionClass =
  "text-muted-foreground hover:text-foreground text-xs underline underline-offset-2 disabled:opacity-40";

export function ToolSettings() {
  const { tools, error, choose, reload } = useTools();
  const { servers, busy, add, check, signIn, turn, remove, ...failed } = useServers(reload);
  const problem = error || failed.error;
  return (
    <div className="flex max-h-[70dvh] flex-col gap-4 overflow-y-auto p-1">
      <p className="text-muted-foreground text-[13px]">
        Unreviewed tools ask every time, unless they are blocked.
      </p>
      {problem && (
        <p role="alert" className="text-destructive text-[13px]">
          {problem}
        </p>
      )}
      {servers.map(({ name, url, state }) => (
        <section key={name} aria-label={name}>
          <div className="flex flex-wrap items-baseline gap-x-3 pb-2">
            <h3 className="text-[13px] font-medium">{name}</h3>
            <p className="text-muted-foreground min-w-0 flex-1 truncate text-xs">
              {url ?? "Built in"}
            </p>
            {state === "sign_in" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => signIn(name)}
                className={actionClass}
              >
                Sign in to {name}
              </button>
            )}
            {url && state === "failing" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => check(name)}
                className={actionClass}
              >
                Try {name} again
              </button>
            )}
            {url && (
              <Switch
                size="sm"
                aria-label={`Use ${name}`}
                className="self-center"
                disabled={busy}
                checked={state !== "off"}
                onCheckedChange={(on) => turn(name, on)}
              />
            )}
            {url && (
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  if (confirm(`Remove ${name}, and the settings of its tools?`)) remove(name);
                }}
                className={actionClass}
              >
                Remove {name}
              </button>
            )}
          </div>
          {PROBLEMS[state] && <p className="text-[13px] text-amber-500">{PROBLEMS[state]}</p>}
          <ul>
            {tools
              ?.filter((tool) => tool.server === name)
              .map((tool) => (
                <Row key={tool.name} tool={tool} choose={choose} />
              ))}
          </ul>
        </section>
      ))}
      <AddServer add={add} busy={busy} />
    </div>
  );
}
