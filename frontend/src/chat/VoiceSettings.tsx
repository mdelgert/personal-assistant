import { Volume2Icon } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Combobox,
  ComboboxCollection,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxGroup,
  ComboboxInput,
  ComboboxItem,
  ComboboxLabel,
  ComboboxList,
} from "@/components/ui/combobox";
import { Switch } from "@/components/ui/switch";
import { checkedFetch, read } from "../api";
import type { VoiceChoice, VoiceState } from "../api-types";
import { prefer, preferences } from "../preferences";
import { ListenerSettings } from "./ListenerSettings";

/** Plays one sound at a time. An audio element would need a looser security policy. */
function usePlayer() {
  const context = useRef<AudioContext>(undefined);
  const playing = useRef<AudioBufferSourceNode>(undefined);
  useEffect(() => () => void context.current?.close(), []);
  return async (url: string) => {
    context.current ??= new AudioContext();
    const file = await (await checkedFetch(url)).arrayBuffer();
    const sound = context.current.createBufferSource();
    sound.buffer = await context.current.decodeAudioData(file);
    sound.connect(context.current.destination);
    playing.current?.stop();
    playing.current = sound;
    sound.start();
  };
}

export function VoiceSettings() {
  const [state, setState] = useState<VoiceState>();
  const [chosen, setChosen] = useState(preferences().voice);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const play = usePlayer();
  useEffect(() => {
    read<VoiceState>("voice").then(setState, (reason: Error) => setError(reason.message));
  }, []);
  const groups = useMemo(() => {
    const kinds = new Map<string, VoiceChoice[]>();
    for (const voice of state?.voices ?? [])
      kinds.set(voice.kind, [...(kinds.get(voice.kind) ?? []), voice]);
    return [...kinds].map(([value, items]) => ({ value, items }));
  }, [state]);
  const find = (id?: string) => state?.voices.find((voice) => voice.id === id);
  const voice = find(chosen) ?? find(state?.default) ?? null;

  const preview = async () => {
    if (!voice) return;
    setBusy(true);
    setError("");
    try {
      await play(`/api/voice/preview/${voice.id}`);
    } catch (reason) {
      setError((reason as Error).message);
    }
    setBusy(false);
  };

  return (
    <section aria-label="Voice" className="flex flex-col gap-2">
      {state?.speaks === false && (
        <p className="text-muted-foreground text-[13px]">
          Voice needs its speech models on the server: scripts/get-speech-models.sh
        </p>
      )}
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
      {state?.speaks && (
        <div className="flex items-center gap-2">
          <Combobox
            items={groups}
            value={voice}
            itemToStringLabel={(item: VoiceChoice) => item.name}
            isItemEqualToValue={(item: VoiceChoice, value: VoiceChoice) => item.id === value.id}
            onValueChange={(next: VoiceChoice | null) => {
              if (!next) return;
              setChosen(next.id);
              prefer({ voice: next.id });
            }}
          >
            <ComboboxInput aria-label="Voice" className="flex-1" />
            <ComboboxContent>
              <ComboboxEmpty>No such voice</ComboboxEmpty>
              <ComboboxList>
                {(group: (typeof groups)[number]) => (
                  <ComboboxGroup key={group.value} items={group.items}>
                    <ComboboxLabel>{group.value}</ComboboxLabel>
                    <ComboboxCollection>
                      {(item: VoiceChoice) => (
                        <ComboboxItem key={item.id} value={item}>
                          {item.name}
                        </ComboboxItem>
                      )}
                    </ComboboxCollection>
                  </ComboboxGroup>
                )}
              </ComboboxList>
            </ComboboxContent>
          </Combobox>
          <Button variant="outline" onClick={preview} disabled={busy}>
            <Volume2Icon />
            Preview
          </Button>
        </div>
      )}
      {state?.speaks && (
        <div className="flex items-center justify-between gap-2 py-1 text-[13px]">
          <label htmlFor="start-with-voice">Start in voice mode</label>
          <Switch
            id="start-with-voice"
            defaultChecked={preferences().startWithVoice ?? false}
            onCheckedChange={(startWithVoice) => prefer({ startWithVoice })}
          />
        </div>
      )}
      <p className="text-muted-foreground text-xs">
        {state?.speaks && "New chats and page loads start in voice mode, with spoken replies. "}
        Saved in this browser.
      </p>
      {state?.speaks && <ListenerSettings now={state.listening} />}
    </section>
  );
}
