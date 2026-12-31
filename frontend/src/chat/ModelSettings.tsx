import { Trash2Icon } from "lucide-react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Combobox,
  ComboboxChip,
  ComboboxChips,
  ComboboxChipsInput,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxItem,
  ComboboxList,
  ComboboxValue,
  useComboboxAnchor,
} from "@/components/ui/combobox";
import { Field, FieldError } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { api, read } from "../api";
import type { ModelInfo, NewProvider, ProviderInfo } from "../api-types";
import { MODELS_CHANGED } from "./useModels";

const ADDRESS_HINTS: Partial<Record<NewProvider["kind"], string>> = {
  ollama: "Empty for this computer, or http://<host>:11434/v1",
  compatible: "https://… or http://…, ending in /v1",
};

/** What goes there can be read on the way. */
function isPlain(address: string) {
  if (!URL.canParse(address)) return false;
  const { protocol, hostname } = new URL(address);
  return protocol === "http:" && !["localhost", "127.0.0.1", "[::1]"].includes(hostname);
}

type Change = (request: Promise<unknown>) => Promise<boolean>;

const defaultOf = (models: ModelInfo[]) => models.find((model) => model.default);
/** What to say if a change to a service took the default model away. */
function movedFrom(before?: ModelInfo, after?: ModelInfo) {
  if (!before || before.name === after?.name) return "";
  if (!after) return `${before.name} is no longer offered, and there is no other model to use.`;
  const where = after.cloud ? ", which is not on this computer" : "";
  return `${before.name} is no longer offered. New chats now use ${after.name}${where}.`;
}

const KINDS = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  openrouter: "OpenRouter",
  ollama: "Ollama",
  compatible: "Works like OpenAI",
};
const path = (name: string, action = "") => `providers/${encodeURIComponent(name)}${action}`;

export function ModelSettings() {
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [error, setError] = useState("");
  const [moved, setMoved] = useState("");
  const [busy, setBusy] = useState(false);
  const reload = useCallback(async () => {
    // Without Ollama there may be no models, but services can still be added.
    const [found, services] = await Promise.all([
      read<ModelInfo[]>("models").catch(() => []),
      read<ProviderInfo[]>("providers"),
    ]);
    setModels(found);
    setProviders(services);
    return found;
  }, []);
  useEffect(() => {
    reload().catch((reason: Error) => setError(reason.message));
  }, [reload]);
  const change: Change = async (request) => {
    setError("");
    setMoved("");
    setBusy(true);
    try {
      await request;
      setMoved(movedFrom(defaultOf(models), defaultOf(await reload())));
      window.dispatchEvent(new Event(MODELS_CHANGED));
      return true;
    } catch (reason) {
      setError((reason as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const choose = async (model: string) => {
    // The owner knows about this one.
    if (await change(api("default-model", { model }, "PUT"))) setMoved("");
  };

  return (
    <section aria-label="Models" className="flex flex-col gap-3">
      <div className="flex items-center gap-2 text-[13px]">
        <span className="flex-1">Model for new chats</span>
        <Select
          value={defaultOf(models)?.name ?? null}
          onValueChange={(model) => model && choose(model)}
        >
          <SelectTrigger aria-label="Model for new chats" className="max-w-64">
            <SelectValue placeholder="Choose a model" />
          </SelectTrigger>
          <SelectContent>
            {models.map(({ name }) => (
              <SelectItem key={name} value={name}>
                {name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {moved && (
        <p role="status" className="text-[13px] text-amber-500">
          {moved}
        </p>
      )}
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
      {providers.map((provider) => (
        <Service key={provider.name} provider={provider} change={change} busy={busy} />
      ))}
      <AddService change={change} busy={busy} />
    </section>
  );
}

function Service({
  provider,
  change,
  busy,
}: {
  provider: ProviderInfo;
  change: Change;
  busy: boolean;
}) {
  const { name, kind, url, models, enabled } = provider;
  const [offered, setOffered] = useState<string[]>();
  const [problem, setProblem] = useState("");
  const anchor = useComboboxAnchor();
  const load = () => {
    if (offered) return;
    setProblem("");
    read<string[]>(path(name, "/models")).then(setOffered, (reason: Error) =>
      setProblem(reason.message),
    );
  };
  return (
    <fieldset aria-label={name} className="flex flex-col gap-1.5 rounded-lg border p-3">
      <div className="flex items-center gap-2 text-[13px]">
        <span className="min-w-0 flex-1">
          <span className="block font-medium">{name}</span>
          <span className="text-muted-foreground block truncate text-xs">
            {KINDS[kind]}
            {kind in ADDRESS_HINTS && ` · ${url}`}
          </span>
        </span>
        <span aria-hidden>{enabled ? "On" : "Off"}</span>
        <Switch
          size="sm"
          aria-label={`Use ${name}`}
          disabled={busy}
          checked={enabled}
          onCheckedChange={(on) => change(api(path(name), { enabled: on }, "PATCH"))}
        />
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={`Remove ${name}`}
          disabled={busy}
          onClick={() => change(api(path(name), undefined, "DELETE"))}
        >
          <Trash2Icon />
        </Button>
      </div>
      <Combobox
        multiple
        items={offered ?? models}
        value={models}
        onOpenChange={(open) => open && load()}
        onValueChange={(chosen: string[]) =>
          change(api(path(name, "/models"), { models: chosen }, "PUT"))
        }
      >
        <ComboboxChips ref={anchor}>
          <ComboboxValue>
            {(chosen: string[]) => (
              <>
                {chosen.map((model) => (
                  <ComboboxChip key={model}>{model}</ComboboxChip>
                ))}
                <ComboboxChipsInput
                  aria-label={`Models from ${name}`}
                  placeholder={chosen.length ? "Add a model" : "Choose models to show in the menu"}
                />
              </>
            )}
          </ComboboxValue>
        </ComboboxChips>
        <ComboboxContent anchor={anchor}>
          <ComboboxEmpty>{offered ? "No such model" : problem || "Loading…"}</ComboboxEmpty>
          <ComboboxList>
            {(model: string) => (
              <ComboboxItem key={model} value={model}>
                {model}
              </ComboboxItem>
            )}
          </ComboboxList>
        </ComboboxContent>
      </Combobox>
    </fieldset>
  );
}

function AddService({ change, busy }: { change: Change; busy: boolean }) {
  const [kind, setKind] = useState<NewProvider["kind"]>("openai");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);
  const elsewhere = kind === "ollama" || kind === "compatible";
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const added = { name: name || kind, kind, url: elsewhere ? url : "", key };
    setError("");
    setChecking(true);
    try {
      await api("providers", added);
      setName("");
      setUrl("");
      setKey("");
      await change(Promise.resolve());
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setChecking(false);
    }
  };
  /** Next to what has to change. */
  const wrong = /\bname$/.test(error)
    ? "name"
    : /\bkey$/.test(error) || !elsewhere
      ? "key"
      : "address";
  const problem = (field: typeof wrong) =>
    error && wrong === field ? <FieldError className="text-[13px]">{error}</FieldError> : null;
  const invalid = (field: typeof wrong) => Boolean(error) && wrong === field;
  return (
    <form
      onSubmit={submit}
      onChange={() => setError("")}
      aria-label="Add a service"
      className="flex flex-col gap-2"
    >
      <h4 className="text-[13px] font-medium">Add a service</h4>
      <div className="flex flex-wrap gap-2">
        <Select
          items={KINDS}
          value={kind}
          onValueChange={(next) => {
            if (next) setKind(next as NewProvider["kind"]);
            setError("");
          }}
        >
          <SelectTrigger aria-label="Kind of service" className="data-[size=default]:h-9">
            <SelectValue />
          </SelectTrigger>
          <SelectContent className="w-max">
            {Object.entries(KINDS).map(([value, label]) => (
              <SelectItem key={value} value={value}>
                {label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Field data-invalid={invalid("name")} className="w-auto min-w-32 flex-1">
          <Input
            aria-label="Service name"
            aria-invalid={invalid("name")}
            placeholder={`Name: ${kind}`}
            title="Up to 20 small letters, digits and hyphens"
            pattern="[a-z0-9\-]{1,20}"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          {problem("name")}
        </Field>
        {elsewhere && (
          <Field data-invalid={invalid("address")}>
            <Input
              aria-label="Service address"
              aria-invalid={invalid("address")}
              type="url"
              placeholder={ADDRESS_HINTS[kind]}
              required={kind !== "ollama"}
              value={url}
              onChange={(event) => setUrl(event.target.value)}
            />
            {problem("address")}
          </Field>
        )}
        <Field data-invalid={invalid("key")} className="w-auto min-w-52 flex-1">
          <Input
            aria-label="Key"
            aria-invalid={invalid("key")}
            type="password"
            autoComplete="off"
            placeholder={elsewhere ? "Key, if it needs one" : "Key"}
            required={!elsewhere}
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          {problem("key")}
        </Field>
        <Button type="submit" disabled={busy || checking} className="h-9">
          {busy || checking ? "Checking…" : "Add"}
        </Button>
      </div>
      {elsewhere && isPlain(url) && (
        <p role="status" className="text-[13px] text-amber-500">
          This connection isn't encrypted, so others on the network could read your chats.
          {key && <strong> Your key will be sent unencrypted too.</strong>} An address with https,
          or an SSH tunnel to this computer, is safer.
        </p>
      )}
      <p className="text-muted-foreground text-xs">
        Unless a service runs on this computer, chats with its models leave it, and the service may
        charge for them. The key is encrypted on the server and never shown again.
      </p>
    </form>
  );
}
