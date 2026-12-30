import { DownloadIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { api, read } from "../api";
import type { Listening, ListeningChange, VoiceState } from "../api-types";
import { speechChanged } from "./speech";

const DEVICES = { cpu: "CPU", gpu: "GPU" };

const size = (bytes: number) =>
  bytes < 1e9 ? `${Math.round(bytes / 1e6)} MB` : `${(bytes / 1e9).toFixed(1)} GB`;

/** Who listens, and on what. The server keeps it, because the models are there. */
export function ListenerSettings({ now }: { now: Listening }) {
  const [state, setState] = useState(now);
  const [error, setError] = useState("");
  const { download, listeners } = state;
  const running = download !== null && !download.problem;
  const wasRunning = useRef(false);
  useEffect(() => {
    // The voice buttons may work now, or no longer.
    if (wasRunning.current && !running) speechChanged();
    wasRunning.current = running;
    if (!running) return;
    const asking = setInterval(
      () =>
        read<VoiceState>("voice").then(
          ({ listening }) => setState(listening),
          () => {},
        ),
      1000,
    );
    return () => clearInterval(asking);
  }, [running]);

  const change = async (next: ListeningChange) => {
    setError("");
    try {
      setState(await (await api("voice/listening", next, "PUT")).json());
      speechChanged();
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const listener = download?.listener ?? state.listener;
  const device = download?.device ?? state.device;
  const chosen = listeners.find(({ id }) => id === listener);
  const name = chosen?.name ?? listener;
  const problem = error || download?.problem;
  const items = Object.fromEntries(listeners.map((each) => [each.id, each.name]));
  return (
    <section aria-label="Listening" className="flex flex-col gap-2 text-[13px]">
      <div className="flex items-center gap-2">
        <span className="flex-1">Listens with</span>
        <Select
          items={items}
          value={listener}
          onValueChange={(next) => next && change({ listener: next })}
        >
          <SelectTrigger aria-label="Listens with">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {listeners.map((each) => (
              <SelectItem key={each.id} value={each.id}>
                {each.name}
                {each.download > 0 && (
                  <span className="flex items-center gap-1 text-muted-foreground">
                    <DownloadIcon aria-label="Download" className="size-3" />
                    {size(each.download)}
                  </span>
                )}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="flex items-center gap-2">
        <span className="flex-1">Runs on</span>
        <Select
          items={DEVICES}
          value={device}
          onValueChange={(next) => next && change({ listener, device: next })}
        >
          <SelectTrigger aria-label="Runs on">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="cpu">CPU</SelectItem>
            <SelectItem value="gpu" disabled={state.gpu_problem !== "" || !chosen?.gpu}>
              GPU
            </SelectItem>
          </SelectContent>
        </Select>
      </div>
      {problem && (
        <p role="alert" className="text-destructive">
          {problem}
        </p>
      )}
      {running && (
        <p>
          Downloading {name}: {download.percent}%
        </p>
      )}
      {!running && (chosen?.download ?? 0) > 0 && (
        <Button
          variant="outline"
          className="self-start"
          onClick={() => change({ listener, device })}
        >
          Download {name}, {size(chosen?.download ?? 0)}
        </Button>
      )}
      <p role="status" className="text-muted-foreground text-xs">
        {state.loaded ? `Loaded now: ${state.loaded}.` : "Nothing is loaded until you talk."}{" "}
        {state.note} {state.gpu_problem || (!chosen?.gpu && `${name} runs on the CPU only.`)} A
        change counts from the next voice chat.
      </p>
    </section>
  );
}
