import { SquareIcon, Volume2Icon } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api, read } from "../api";
import type { Tuning, VoiceState } from "../api-types";
import { prefer, preferences, tuning } from "../preferences";
import { conversation } from "../voice/conversation";
import { ListenerSettings } from "./ListenerSettings";
import { MicrophoneSettings } from "./MicrophoneSettings";
import { MicrophoneTest } from "./MicrophoneTest";
import { RestoreDefault } from "./RestoreDefault";
import { SettingRow, SliderRow, SwitchRow } from "./SettingRow";
import { serverSpeech, speechChanged } from "./speech";
import { VoicePicker } from "./VoicePicker";

type Choices = Required<Tuning>;
type Draft = Choices & { startWithVoice: boolean };

/** What counts now. A voice that is gone gives way to the default. */
function saved({ defaults, voices }: VoiceState): Draft {
  const now = { ...defaults, ...tuning() } as Choices;
  const there = (id: string) => voices.some((voice) => voice.id === id);
  if (!there(now.voice)) now.voice = (defaults as Choices).voice;
  if (!there(now.second)) now.second = "";
  return { ...now, startWithVoice: preferences().startWithVoice ?? false };
}

/** Only what differs from the defaults is kept, so that better defaults still arrive. */
function save({ startWithVoice, ...next }: Draft, defaults: Tuning) {
  const changed = Object.entries(next).filter(
    ([name, value]) => value !== defaults[name as keyof Tuning],
  );
  prefer({ tuning: Object.fromEntries(changed), voice: undefined, startWithVoice });
  conversation.tune();
}

const same = (one: Draft, other: Draft) =>
  Object.entries(one).every(([name, value]) => value === other[name as keyof Draft]);

/** Speaks with the choices on the screen, saved or not. */
function Preview({ sample, how }: { sample: string; how: Tuning }) {
  const [text, setText] = useState(sample);
  const [error, setError] = useState("");
  const [playing, setPlaying] = useState<ReturnType<typeof serverSpeech>>();
  const latest = useRef(playing);
  latest.current = playing;
  useEffect(() => () => latest.current?.cancel(), []);
  const play = () => {
    setError("");
    const now = serverSpeech(text, how);
    now.subscribe(() => {
      setPlaying((playing) => (playing === now ? undefined : playing));
      if (now.status.type === "ended" && now.status.reason === "error")
        setError((now.status.error as Error).message);
    });
    setPlaying(now);
  };
  return (
    <>
      <Textarea
        aria-label="Preview text"
        maxLength={500}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="min-h-0"
      />
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      <Button
        type="button"
        variant="outline"
        className="self-start"
        disabled={!text.trim()}
        onClick={() => (playing ? playing.cancel() : play())}
      >
        {playing ? <SquareIcon /> : <Volume2Icon />}
        {playing ? "Stop preview" : "Preview"}
      </Button>
    </>
  );
}

function VoiceForm({ state, reload }: { state: VoiceState; reload: () => Promise<void> }) {
  const { voices } = state;
  const defaults = state.defaults as Choices;
  const [kept, setKept] = useState(() => saved(state));
  const [draft, setDraft] = useState(kept);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const change = (next: Partial<Draft>) => setDraft((draft) => ({ ...draft, ...next }));
  const keep = (next: Draft) => {
    save(next, defaults);
    setKept(next);
    setDraft(next);
    setDone(true);
  };
  const restore = async () => {
    setError("");
    try {
      await api("voice/listening", undefined, "DELETE");
      keep({ ...defaults, startWithVoice: false });
      setDone(false);
      speechChanged();
      await reload();
    } catch (reason) {
      setError((reason as Error).message);
    }
  };
  const { startWithVoice, ...how } = draft;
  const name = (id: string) => voices.find((voice) => voice.id === id)?.name;
  const unchanged = same(draft, kept);
  return (
    <form
      aria-label="Voice settings"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        keep(draft);
      }}
      className="flex flex-col gap-2"
    >
      <SettingRow name="Voice">
        <VoicePicker
          label="Voice"
          voices={voices}
          value={draft.voice}
          onChange={(voice) => change({ voice })}
        />
      </SettingRow>
      <SettingRow name="Blend with">
        <VoicePicker
          label="Blend with"
          optional
          voices={voices}
          value={draft.second}
          onChange={(second) => change({ second })}
        />
      </SettingRow>
      {draft.second && (
        <>
          <SliderRow
            name="Share of the first voice"
            min={0}
            max={100}
            step={5}
            value={draft.share}
            shown={`${draft.share}/${100 - draft.share}`}
            onChange={(share) => change({ share })}
          />
          <p className="text-muted-foreground text-xs">
            {draft.share}% {name(draft.voice)} and {100 - draft.share}% {name(draft.second)}
          </p>
        </>
      )}
      <SliderRow
        name="Speed"
        min={0.5}
        max={2}
        step={0.05}
        value={draft.speed}
        shown={`${draft.speed.toFixed(2)}×`}
        onChange={(speed) => change({ speed })}
      />
      <Preview sample={state.sample} how={how} />
      <MicrophoneSettings how={how} onChange={change} />
      <MicrophoneTest how={how} />
      <SwitchRow
        name="Start in voice mode"
        on={startWithVoice}
        onChange={(startWithVoice) => change({ startWithVoice })}
      />
      <p className="text-muted-foreground text-xs">
        Voices from other languages read English with an accent. In voice mode, new chats and page
        loads start a voice chat. Saved in this browser.
      </p>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <RestoreDefault
          label="Restore defaults"
          title="Restore the default voice settings?"
          lost="Your choices in this section are reset, including who listens."
          disabled={false}
          restore={() => void restore()}
        />
        <Button type="submit" variant="outline" disabled={unchanged}>
          {done && unchanged ? "Saved" : "Save"}
        </Button>
      </div>
    </form>
  );
}

export function VoiceSettings() {
  const [state, setState] = useState<VoiceState>();
  const [loads, setLoads] = useState(0);
  const [error, setError] = useState("");
  const load = async () => {
    setState(await read<VoiceState>("voice"));
    setLoads((loads) => loads + 1);
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: once
  useEffect(() => {
    load().catch((reason: Error) => setError(reason.message));
  }, []);
  return (
    <section aria-label="Voice" className="flex flex-col gap-4 text-[13px]">
      {state?.speaks === false && (
        <p className="text-muted-foreground">
          Voice needs its speech models on the server: scripts/get-speech-models.sh
        </p>
      )}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {state?.speaks && (
        <>
          <VoiceForm state={state} reload={load} />
          <ListenerSettings key={loads} now={state.listening} />
        </>
      )}
    </section>
  );
}
