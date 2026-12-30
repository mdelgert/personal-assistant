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
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { api, read } from "../api";
import type { ModelInfo, NewProvider, ProviderInfo } from "../api-types";
import { MODELS_CHANGED } from "./useModels";

type Change = (request: Promise<unknown>) => Promise<boolean>;

const KINDS = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  openrouter: "OpenRouter",
  ollama: "Ollama on another computer",
  compatible: "Works like OpenAI",
};
const path = (name: string, action = "") => `providers/${encodeURIComponent(name)}${action}`;

export function ModelSettings() {
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const reload = useCallback(async () => {
    // Without Ollama there may be no models, but services can still be added.
    const [found, services] = await Promise.all([
      read<ModelInfo[]>("models").catch(() => []),
      read<ProviderInfo[]>("providers"),
    ]);
    setModels(found);
    setProviders(services);
  }, []);
  useEffect(() => {
    reload().catch((reason: Error) => setError(reason.message));
  }, [reload]);
  const change: Change = async (request) => {
    setError("");
    setBusy(true);
    try {
      await request;
      await reload();
      window.dispatchEvent(new Event(MODELS_CHANGED));
      return true;
    } catch (reason) {
      setError((reason as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label="Models" className="flex flex-col gap-3">
      <h3 className="text-[13px] font-medium">Models</h3>
      <div className="flex items-center gap-2 text-[13px]">
        <span className="flex-1">Model for new chats</span>
        <Select
          value={models.find((model) => model.default)?.name ?? null}
          onValueChange={(model) => model && change(api("default-model", { model }, "PUT"))}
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
  const { name, kind, models } = provider;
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
        <span className="font-medium">{name}</span>
        <span className="text-muted-foreground flex-1 truncate">{KINDS[kind]}</span>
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
                  placeholder={chosen.length ? "" : "Choose models to show in the menu"}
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
  const elsewhere = kind === "ollama" || kind === "compatible";
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const added = { name: name || kind, kind, url: elsewhere ? url : "", key };
    if (!(await change(api("providers", added)))) return;
    setName("");
    setUrl("");
    setKey("");
  };
  return (
    <form onSubmit={submit} aria-label="Add a service" className="flex flex-col gap-2">
      <h4 className="text-[13px] font-medium">Add a service</h4>
      <div className="flex flex-wrap gap-2">
        <Select
          items={KINDS}
          value={kind}
          onValueChange={(next) => next && setKind(next as NewProvider["kind"])}
        >
          <SelectTrigger aria-label="Kind of service" className="data-[size=default]:h-9">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {Object.entries(KINDS).map(([value, label]) => (
              <SelectItem key={value} value={value}>
                {label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input
          aria-label="Service name"
          placeholder={`Name: ${kind}`}
          title="Up to 20 small letters, digits and hyphens"
          pattern="[a-z0-9\-]{1,20}"
          value={name}
          onChange={(event) => setName(event.target.value)}
          className="min-w-32 flex-1"
        />
        {elsewhere && (
          <Input
            aria-label="Service address"
            type="url"
            placeholder="https://… ending in /v1"
            required
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            className="w-full"
          />
        )}
        <Input
          aria-label="Key"
          type="password"
          autoComplete="off"
          placeholder={elsewhere ? "Key, if it needs one" : "Key"}
          required={!elsewhere}
          value={key}
          onChange={(event) => setKey(event.target.value)}
          className="min-w-52 flex-1"
        />
        <Button type="submit" disabled={busy} className="h-9">
          {busy ? "Checking…" : "Add"}
        </Button>
      </div>
      <p className="text-muted-foreground text-xs">
        Chats with a service's models leave this computer, and the service may charge for them. The
        key is encrypted on the server and never shown again.
      </p>
    </form>
  );
}
