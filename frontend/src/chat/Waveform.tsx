import type { PipecatClient } from "@pipecat-ai/client-js";
import { PipecatClientProvider, VoiceVisualizer } from "@pipecat-ai/client-react";

/** Moves with both voices: see `seen` in sound.ts. Loaded with the first conversation, like the rest of Pipecat. */
export default function Waveform({ client }: { client: PipecatClient }) {
  return (
    <PipecatClientProvider client={client}>
      <VoiceVisualizer
        participantType="local"
        barColor="#ec4899"
        barCount={16}
        barGap={2}
        barWidth={3}
        barMaxHeight={24}
      />
    </PipecatClientProvider>
  );
}
