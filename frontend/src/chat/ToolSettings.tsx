import { ChevronRightIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useCallback, useState } from "react";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { NewServer, ServerInfo, ServerState, Setting, ToolInfo } from "../api-types";
import { AddServer } from "./AddServer";
import { useServers } from "./useServers";
import { SETTINGS, useTools } from "./useTools";

const badgeClass = "rounded-sm border px-1 py-px text-[11px]";

const LOCKS = {
  ask: "Locked on the server: always asks",
  block: "Locked on the server: blocked",
};

/** With more tools than this, a server has a filter. */
const MANY = 8;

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

/** Two lines of it, and the rest on request. */
function Description({ tool }: { tool: ToolInfo }) {
  const [open, setOpen] = useState(false);
  const [cut, setCut] = useState(false);
  const measure = useCallback((text: HTMLParagraphElement) => {
    const observer = new ResizeObserver(() => setCut(text.scrollHeight > text.clientHeight));
    observer.observe(text);
    return () => observer.disconnect();
  }, []);
  return (
    <>
      <p
        ref={measure}
        className={`text-muted-foreground text-xs break-words ${open ? "" : "line-clamp-2"}`}
      >
        {tool.description}
      </p>
      {(cut || open) && (
        <Button
          variant="link"
          size="xs"
          className="px-0"
          aria-expanded={open}
          aria-label={`${open ? "Less" : "More"} about ${tool.title}`}
          onClick={() => setOpen(!open)}
        >
          {open ? "Less" : "More"}
        </Button>
      )}
    </>
  );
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
        <Description tool={tool} />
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

/** What is known about it. `read_only` is only true if the owner trusts the server that says so. */
function kindOf({ read_only, hints }: ToolInfo) {
  if (read_only) return "reading";
  return hints.destructive || hints.read_only === false ? "writing" : "unconfirmed";
}

function Group({
  title,
  note,
  server,
  settable,
  tools,
  choose,
}: {
  title: string;
  note?: string;
  server: string;
  /** Not if it has all the server's tools, or only shows some of its own. */
  settable: boolean;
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
        {settable && (
          <SettingSelect
            label={`Setting for all ${title.toLowerCase()} in ${server}`}
            tools={tools}
            choose={(group, setting) => chooseGroup(group, setting, choose)}
          />
        )}
      </div>
      {note && <p className="text-muted-foreground pb-2 text-xs">{note}</p>}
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
  const [filter, setFilter] = useState("");
  const wanted = filter.trim().toLowerCase();
  const shown = tools.filter((tool) =>
    `${tool.title} ${tool.name} ${tool.description}`.toLowerCase().includes(wanted),
  );
  const mixed = new Set(tools.map(kindOf)).size > 1;
  const unreviewed = tools.filter((tool) => !tool.reviewed).length;
  return (
    <Collapsible
      render={<section aria-label={name} />}
      className="rounded-lg border"
      onOpenChange={() => setFilter("")}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 p-3">
        <CollapsibleTrigger
          aria-label={`Tools of ${name}${unreviewed ? `, ${unreviewed} unreviewed` : ""}`}
          className="group flex min-w-40 flex-1 items-center gap-2 self-stretch rounded-md text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <ChevronRightIcon className="text-muted-foreground size-4 shrink-0 transition-transform group-aria-expanded:rotate-90" />
          <span className="min-w-0">
            <span className="flex flex-wrap items-center gap-1.5">
              <span className="text-sm font-medium">{name}</span>
              {unreviewed > 0 && (
                <span className={`${badgeClass} border-amber-500/50 text-amber-500`}>
                  {unreviewed} unreviewed
                </span>
              )}
            </span>
            <span className="text-muted-foreground block truncate text-xs">
              {url ?? "Built-in server"}
            </span>
          </span>
        </CollapsibleTrigger>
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
        {tools.length > 0 && (
          <div className="flex items-center justify-between gap-2 max-sm:w-full">
            <span className="text-[13px]">
              {tools.length === 1 ? "1 tool" : `All ${tools.length} tools`}
            </span>
            <SettingSelect
              label={`Setting for all tools in ${name}`}
              tools={tools}
              choose={(group, setting) => chooseGroup(group, setting, choose)}
            />
          </div>
        )}
        {PROBLEMS[state] && (
          <div className="flex w-full flex-wrap items-center justify-between gap-2">
            <p className="text-[13px] text-amber-500">{PROBLEMS[state]}</p>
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
          </div>
        )}
      </div>
      <CollapsibleContent className="border-t p-3">
        <div className="flex items-start justify-between gap-3">
          <div className="text-muted-foreground min-w-0 text-[13px] break-words">
            {about && <p>{about}</p>}
            {url && <p>{url}</p>}
          </div>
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
        {tools.length > MANY && (
          <Input
            type="search"
            aria-label={`Find a tool in ${name}`}
            placeholder="Find a tool"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            className="mt-3"
          />
        )}
        {tools.length > 0 && shown.length === 0 && (
          <p className="text-muted-foreground pt-3 text-[13px]">No such tool</p>
        )}
        <Group
          title="Read-only tools"
          server={name}
          settable={mixed && !wanted}
          tools={shown.filter((tool) => kindOf(tool) === "reading")}
          choose={choose}
        />
        <Group
          title="Unconfirmed tools"
          note="The app treats these as tools that make changes. Either the server didn't say what they do, or it says they only read and you haven't said that you trust it."
          server={name}
          settable={mixed && !wanted}
          tools={shown.filter((tool) => kindOf(tool) === "unconfirmed")}
          choose={choose}
        />
        <Group
          title="Write and delete tools"
          server={name}
          settable={mixed && !wanted}
          tools={shown.filter((tool) => kindOf(tool) === "writing")}
          choose={choose}
        />
      </CollapsibleContent>
    </Collapsible>
  );
}

export function ToolSettings() {
  const { tools, error, choose, reload } = useTools();
  const servers = useServers(reload);
  const [adding, setAdding] = useState(false);
  const problem = error || servers.error;
  const add = async (server: NewServer) => {
    const added = await servers.add(server);
    if (added) setAdding(false);
    return added;
  };
  return (
    <div className="flex flex-col gap-2">
      <Collapsible open={adding} onOpenChange={setAdding} className="pb-1">
        <div className="flex items-center justify-between gap-3">
          <p className="text-muted-foreground text-[13px]">
            Open a server to set its tools one by one. Unreviewed tools always ask, unless blocked.
          </p>
          <CollapsibleTrigger render={<Button variant={adding ? "outline" : "default"} />}>
            {!adding && <PlusIcon />}
            {adding ? "Cancel" : "Add server"}
          </CollapsibleTrigger>
        </div>
        {/* Kept, so what is half typed is there when it opens again. */}
        <CollapsibleContent keepMounted className="mt-3 rounded-lg border p-3">
          <AddServer add={add} busy={servers.busy} />
        </CollapsibleContent>
      </Collapsible>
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
    </div>
  );
}
