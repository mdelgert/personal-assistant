import { useMemo } from "react";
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
import type { VoiceChoice } from "../api-types";

const NONE: VoiceChoice = { id: "", name: "None", kind: "" };

export function VoicePicker(props: {
  label: string;
  voices: VoiceChoice[];
  value: string;
  /** Offers None, which is an empty value. */
  optional?: boolean;
  onChange: (id: string) => void;
}) {
  const { voices, optional } = props;
  const groups = useMemo(() => {
    const kinds = new Map<string, VoiceChoice[]>(optional ? [["No voice", [NONE]]] : []);
    for (const voice of voices) kinds.set(voice.kind, [...(kinds.get(voice.kind) ?? []), voice]);
    return [...kinds].map(([value, items]) => ({ value, items }));
  }, [voices, optional]);
  const chosen = voices.find((voice) => voice.id === props.value) ?? (optional ? NONE : null);
  return (
    <Combobox
      items={groups}
      value={chosen}
      itemToStringLabel={(item: VoiceChoice) => item.name}
      isItemEqualToValue={(item: VoiceChoice, value: VoiceChoice) => item.id === value.id}
      onValueChange={(next: VoiceChoice | null) => next && props.onChange(next.id)}
    >
      <ComboboxInput aria-label={props.label} className="w-48" />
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
  );
}
