import { Trash2Icon } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { ServerInfo, ServerState, Setting, ToolInfo } from "../api-types";
import { AddServer } from "./AddServer";
import { useServers } from "./useServers";
import { SETTINGS, useTools } from "./useTools";

const badgeClass = "rounded-sm border px-1 py-px text-[11px]";

const LOCKS = {
  ask: "Locked on the server: always asks",
  block: "Locked on the server: blocked",
};

type Choose = (tools: ToolInfo[], setting: Setting) => void;

/** One tool's setting, or that of a whole group, which is Mixed if its tools differ. */
function SettingSelect({
  label,
  tools,
  choose,
}: {
  label: string;
  tools: ToolInfo[];
  choose: Choose;
}) {
  const [first] = tools;
  const same = tools.every((tool) => tool.setting === first?.setting);
  return (
    <Select
      items={SETTINGS}
      value={same ? (first?.setting ?? null) : null}
      onValueChange={(setting: Setting | null) => setting && choose(tools, setting)}
    >
      <SelectTrigger aria-label={label} size="sm" className="w-36 text-[13px]">
        <SelectValue placeholder="Mixed" />
      </SelectTrigger>
      <SelectContent alignItemWithTrigger={false}>
        {Object.entries(SETTINGS).map(([setting, text]) => (
          <SelectItem key={setting} value={setting}>
            {text}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** Allowing a whole group can let through a tool that the owner didn't think of. */
function chooseGroup(tools: ToolInfo[], setting: Setting, choose: Choose) {
  const risky = tools.filter((tool) => !tool.read_only || !tool.reviewed);
  const names = risky.map((tool) => tool.title).join(", ");
  if (
    setting === "always_allow" &&
    risky.length > 0 &&
    !confirm(`These can make changes, or are unreviewed, and will run without asking: ${names}.`)
  )
    return;
  choose(tools, setting);
}

function Row({ tool, choose }: { tool: ToolInfo; choose: Choose }) {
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
        <Button variant="link" size="xs" onClick={() => choose([tool], tool.setting)}>
          Mark {tool.title} as reviewed
        </Button>
      )}
      <SettingSelect label={`Setting for ${tool.title}`} tools={[tool]} choose={choose} />
    </li>
  );
}

function Group({
  title,
  server,
  whole,
  tools,
  choose,
}: {
  title: string;
  server: string;
  /** It has all the server's tools, so the server's own setting is enough. */
  whole: boolean;
  tools: ToolInfo[];
  choose: Choose;
}) {
  if (tools.length === 0) return null;
  return (
    <section aria-label={`${title} in ${server}`} className="pt-3">
      <div className="flex items-center justify-between gap-3 pb-2">
        <h4 className="text-muted-foreground text-xs font-medium">
          {title} ({tools.length})
        </h4>
        {!whole && (
          <SettingSelect
            label={`Setting for all ${title.toLowerCase()} in ${server}`}
            tools={tools}
            choose={(group, setting) => chooseGroup(group, setting, choose)}
          />
        )}
      </div>
      <ul>
        {tools.map((tool) => (
          <Row key={tool.name} tool={tool} choose={choose} />
        ))}
      </ul>
    </section>
  );
}

const PROBLEMS: Record<ServerState, string> = {
  ready: "",
  failing: "This server isn't answering, or refuses its token.",
  sign_in: "This server needs you to sign in.",
  off: "Off. The assistant can't use its tools. Their settings are kept.",
};

type Servers = ReturnType<typeof useServers>;

function Connector({
  server: { name, url, about, state },
  tools,
  choose,
  servers: { busy, signIn, check, turn, remove },
}: {
  server: ServerInfo;
  tools: ToolInfo[];
  choose: Choose;
  servers: Servers;
}) {
  const reading = tools.filter((tool) => tool.read_only);
  const writing = tools.filter((tool) => !tool.read_only);
  return (
    <section aria-label={name} className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h3 className="text-sm font-medium">{name}</h3>
        <p className="text-muted-foreground min-w-0 flex-1 truncate text-xs">
          {url ?? "Built-in server"}
        </p>
        {state === "sign_in" && (
          <Button size="sm" disabled={busy} onClick={() => signIn(name)}>
            Sign in to {name}
          </Button>
        )}
        {state === "failing" && (
          <Button variant="outline" size="sm" disabled={busy} onClick={() => check(name)}>
            Try {name} again
          </Button>
        )}
        <span className="flex items-center gap-1.5 text-[13px]">
          <span aria-hidden>{state === "off" ? "Off" : "On"}</span>
          <Switch
            size="sm"
            aria-label={`Use ${name}`}
            disabled={busy}
            checked={state !== "off"}
            onCheckedChange={(on) => turn(name, on)}
          />
        </span>
        <Button
          variant="destructive"
          size="sm"
          aria-label={`Delete ${name}`}
          disabled={busy}
          onClick={() => {
            if (confirm(`Delete ${name}, and the settings of its tools?`)) remove(name);
          }}
        >
          <Trash2Icon />
          Delete
        </Button>
      </div>
      {about && <p className="text-muted-foreground pt-1 text-[13px]">{about}</p>}
      {PROBLEMS[state] && <p className="pt-1 text-[13px] text-amber-500">{PROBLEMS[state]}</p>}
      {tools.length > 1 && (
        <div className="flex items-center justify-between gap-3 pt-3">
          <p className="text-[13px]">
            All {tools.length} tools of {name}
          </p>
          <SettingSelect
            label={`Setting for all tools in ${name}`}
            tools={tools}
            choose={(group, setting) => chooseGroup(group, setting, choose)}
          />
        </div>
      )}
      <Group
        title="Read-only tools"
        server={name}
        whole={writing.length === 0}
        tools={reading}
        choose={choose}
      />
      <Group
        title="Write and delete tools"
        server={name}
        whole={reading.length === 0}
        tools={writing}
        choose={choose}
      />
    </section>
  );
}

export function ToolSettings() {
  const { tools, error, choose, reload } = useTools();
  const servers = useServers(reload);
  const problem = error || servers.error;
  return (
    <div className="flex max-h-[70dvh] flex-col gap-4 overflow-y-auto p-1">
      <p className="text-muted-foreground text-[13px]">
        Each box is one MCP server, with the tools it brings. Set all its tools at once, a group, or
        one by one. Unreviewed tools ask every time, unless they are blocked. A server can still ask
        you a question of its own while a tool runs, whatever the setting.
      </p>
      {problem && (
        <p role="alert" className="text-destructive text-[13px]">
          {problem}
        </p>
      )}
      {servers.servers.map((server) => (
        <Connector
          key={server.name}
          server={server}
          tools={tools?.filter((tool) => tool.server === server.name) ?? []}
          choose={choose}
          servers={servers}
        />
      ))}
      {servers.removed.map((name) => (
        <p key={name} className="flex items-center justify-between gap-3 text-[13px]">
          The built-in server {name} was deleted.
          <Button
            variant="outline"
            size="sm"
            disabled={servers.busy}
            onClick={() => servers.restore(name)}
          >
            Add {name} back
          </Button>
        </p>
      ))}
      <AddServer add={servers.add} busy={servers.busy} />
    </div>
  );
}
