import type { Setting, ToolInfo } from "../api-types";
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

export function ToolSettings() {
  const { tools, error, choose } = useTools();
  const servers = [...new Set(tools?.map((tool) => tool.server))];
  return (
    <div className="flex max-h-[70dvh] flex-col gap-4 overflow-y-auto">
      <p className="text-muted-foreground text-[13px]">
        Unreviewed tools ask every time, unless they are blocked.
      </p>
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
      {tools?.length === 0 && <p className="text-[13px]">No server offers any tools yet.</p>}
      {servers.map((server) => (
        <section key={server} aria-label={server}>
          <h3 className="pb-2 text-[13px] font-medium">{server}</h3>
          <ul>
            {tools
              ?.filter((tool) => tool.server === server)
              .map((tool) => (
                <Row key={tool.name} tool={tool} choose={choose} />
              ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
