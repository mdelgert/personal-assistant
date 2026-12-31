import { ArrowDownIcon, ArrowUpIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { type FormEvent, useEffect, useEffectEvent, useState } from "react";
import { TooltipIconButton } from "@/components/assistant-ui/elements/tooltip-icon-button";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, read } from "../api";
import type { SavedStarters, Starter } from "../api-types";
import { RestoreDefault } from "./RestoreDefault";
import { STARTERS_CHANGED } from "./Suggestions";

type Row = Starter & { id: string };

const asRow = ({ label, prompt }: Starter): Row => ({ id: crypto.randomUUID(), label, prompt });
const same = (some: Starter[], others: Starter[] = []) =>
  some.length === others.length &&
  some.every(({ label, prompt }, index) => {
    const other = others[index];
    return label === other?.label && prompt === other.prompt;
  });

export function StarterSettings() {
  const [saved, setSaved] = useState<SavedStarters>();
  const [rows, setRows] = useState<Row[]>([]);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const show = (now: SavedStarters) => {
    setSaved(now);
    setRows(now.starters.map(asRow));
  };
  const save = async (starters: Starter[]) => {
    if (starters.some(({ label, prompt }) => !label.trim() || !prompt.trim()))
      return setError("Each starter needs a name and a prompt");
    setError("");
    try {
      const body = { starters: starters.map(({ label, prompt }) => ({ label, prompt })) };
      show(await (await api("starters", body, "PUT")).json());
      setDone(true);
      window.dispatchEvent(new Event(STARTERS_CHANGED));
    } catch (reason) {
      setError((reason as Error).message);
    }
  };
  const edit = (id: string, change: Partial<Starter>) =>
    setRows(rows.map((row) => (row.id === id ? { ...row, ...change } : row)));
  const move = (from: number, to: number) => {
    const next = [...rows];
    next.splice(to, 0, ...next.splice(from, 1));
    setRows(next);
  };
  const unchanged = same(rows, saved?.starters);
  // The default can change while this is open. What is half typed stays.
  const loaded = useEffectEvent((now: SavedStarters) => (unchanged ? show(now) : setSaved(now)));
  useEffect(() => {
    const load = () =>
      void read<SavedStarters>("starters").then(loaded, (reason: Error) =>
        setError(reason.message),
      );
    load();
    window.addEventListener(STARTERS_CHANGED, load);
    return () => window.removeEventListener(STARTERS_CHANGED, load);
  }, []);
  const full = rows.length >= (saved?.most ?? 0);
  return (
    <form
      aria-label="Starters"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        void save(rows);
      }}
      className="flex flex-col gap-3"
    >
      <p className="text-muted-foreground text-xs">
        The buttons on an empty chat. Each has a name, and sends its prompt. At most {saved?.most}.
      </p>
      {rows.map((row, index) => (
        <fieldset
          key={row.id}
          aria-label={`Starter ${index + 1}`}
          className="flex flex-col gap-2 rounded-lg border p-3"
        >
          <div className="flex items-center gap-1">
            <Input
              aria-label="Name"
              placeholder="Name"
              maxLength={40}
              value={row.label}
              onChange={(event) => edit(row.id, { label: event.target.value })}
            />
            <TooltipIconButton
              tooltip="Move up"
              disabled={index === 0}
              onClick={() => move(index, index - 1)}
            >
              <ArrowUpIcon />
            </TooltipIconButton>
            <TooltipIconButton
              tooltip="Move down"
              disabled={index === rows.length - 1}
              onClick={() => move(index, index + 1)}
            >
              <ArrowDownIcon />
            </TooltipIconButton>
            <TooltipIconButton
              tooltip="Remove"
              onClick={() => setRows(rows.filter(({ id }) => id !== row.id))}
            >
              <Trash2Icon />
            </TooltipIconButton>
          </div>
          <Textarea
            aria-label="Prompt"
            placeholder="What it sends"
            maxLength={4000}
            value={row.prompt}
            onChange={(event) => edit(row.id, { prompt: event.target.value })}
            className="max-h-40 min-h-0"
          />
        </fieldset>
      ))}
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={!saved || full}
          onClick={() => setRows([...rows, asRow({ label: "", prompt: "" })])}
        >
          <PlusIcon />
          Add
        </Button>
        <span className="flex-1" />
        <RestoreDefault
          title="Restore the default starters?"
          lost="Your own starters are deleted."
          disabled={!saved || same(rows, saved.default)}
          restore={() => void save(saved?.default ?? [])}
        />
        <Button type="submit" variant="outline" disabled={!saved || unchanged}>
          {done && unchanged ? "Saved" : "Save"}
        </Button>
      </div>
    </form>
  );
}
