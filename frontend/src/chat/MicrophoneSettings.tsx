import type { Tuning } from "../api-types";
import { SliderRow, SwitchRow } from "./SettingRow";

const seconds = (value: number) => `${value.toFixed(1)} s`;

/** What keeps noise and other people out of a voice chat. */
export function MicrophoneSettings(props: {
  how: Required<Tuning>;
  onChange: (next: Partial<Tuning>) => void;
}) {
  const { how, onChange } = props;
  return (
    <fieldset className="flex flex-col gap-2 border-t pt-3">
      <legend className="sr-only">Microphone</legend>
      <SwitchRow
        name="Noise suppression"
        on={how.noise_suppression}
        onChange={(noise_suppression) => onChange({ noise_suppression })}
      />
      <SwitchRow
        name="Echo cancellation"
        on={how.echo_cancellation}
        onChange={(echo_cancellation) => onChange({ echo_cancellation })}
      />
      <SwitchRow
        name="Automatic gain"
        on={how.auto_gain}
        onChange={(auto_gain) => onChange({ auto_gain })}
      />
      <SliderRow
        name="Sensitivity"
        min={0}
        max={100}
        step={5}
        value={how.sensitivity}
        shown={`${how.sensitivity}%`}
        onChange={(sensitivity) => onChange({ sensitivity })}
      />
      <SliderRow
        name="Shortest speech"
        min={0.1}
        max={1}
        step={0.1}
        value={how.shortest}
        shown={seconds(how.shortest)}
        onChange={(shortest) => onChange({ shortest })}
      />
      <SliderRow
        name="Pause that ends speech"
        min={0.2}
        max={2}
        step={0.1}
        value={how.pause}
        shown={seconds(how.pause)}
        onChange={(pause) => onChange({ pause })}
      />
      <p className="text-muted-foreground text-xs">
        If it hears people further away, lower the sensitivity. If coughs and clicks interrupt it,
        raise the shortest speech, though it may then miss a quick "yes". A shorter pause answers
        sooner, but splits sentences. Automatic gain also makes distant voices louder. Without echo
        cancellation it can hear itself, unless you wear a headset.
      </p>
    </fieldset>
  );
}
