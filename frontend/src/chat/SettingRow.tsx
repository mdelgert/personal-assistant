import { type ReactNode, useId } from "react";
import { Switch } from "@/components/ui/switch";

export function SettingRow({ name, children }: { name: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-8 items-center justify-between gap-4">
      {name}
      {children}
    </div>
  );
}

export function SwitchRow(props: { name: string; on: boolean; onChange: (on: boolean) => void }) {
  const id = useId();
  return (
    <SettingRow name={<label htmlFor={id}>{props.name}</label>}>
      <Switch id={id} checked={props.on} onCheckedChange={props.onChange} />
    </SettingRow>
  );
}

export function SliderRow(props: {
  name: string;
  value: number;
  min: number;
  max: number;
  step: number;
  /** The value in words. */
  shown: string;
  onChange: (value: number) => void;
}) {
  const id = useId();
  return (
    <SettingRow name={<label htmlFor={id}>{props.name}</label>}>
      <span className="flex min-w-0 items-center gap-3">
        <input
          id={id}
          type="range"
          min={props.min}
          max={props.max}
          step={props.step}
          value={props.value}
          aria-valuetext={props.shown}
          onChange={(event) => props.onChange(event.target.valueAsNumber)}
          className="phone:w-28 w-40 accent-primary"
        />
        <span aria-hidden className="w-20 text-right text-muted-foreground tabular-nums">
          {props.shown}
        </span>
      </span>
    </SettingRow>
  );
}
