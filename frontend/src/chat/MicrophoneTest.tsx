import { CircleIcon, MicIcon, PlayIcon, SquareIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { Tuning } from "../api-types";
import { conversation } from "../voice/conversation";
import { LONGEST_CLIP, OFF, MicrophoneTest as Test } from "../voice/microphoneTest";

const READ_THIS =
  "On Saturday morning we packed a small lunch, checked the weather twice, and drove out to the " +
  "lake. Nobody had remembered the map, so we followed the river until the road ran out. Was it " +
  "the right place? Probably not, but the water was clear and the coffee was still warm.";

const percent = (part: number) => `${Math.round(100 * Math.min(1, Math.max(0, part)))}%`;

function Meter({ level, limit, speech }: { level: number; limit: number; speech: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <meter
        aria-label="Input level"
        min={0}
        max={100}
        value={Math.round(level * 100)}
        className="sr-only"
      />
      <div aria-hidden className="relative h-3 flex-1 overflow-hidden rounded-full bg-muted">
        <div
          className={cn("h-full", speech ? "bg-green-600" : "bg-muted-foreground")}
          style={{ width: percent(level) }}
        />
        <div className="absolute inset-y-0 w-0.5 bg-foreground" style={{ left: percent(limit) }} />
      </div>
      <span
        role="status"
        aria-label="Detected"
        className={cn("w-16 text-right", speech ? "text-green-600" : "text-muted-foreground")}
      >
        {speech ? "Speech" : "No speech"}
      </span>
    </div>
  );
}

/** Tries the settings on the screen, saved or not. */
export function MicrophoneTest({ how }: { how: Tuning }) {
  const [state, setState] = useState(OFF);
  const test = useRef<Test>(undefined);
  const panel = useRef<HTMLElement>(null);
  const { status, clips, recording, playing } = state;
  // The form makes a new object each time it is drawn, also when nothing was changed.
  const wanted = JSON.stringify(how);
  useEffect(() => test.current?.tune(JSON.parse(wanted)), [wanted]);
  useEffect(() => {
    if (!panel.current) return;
    // Another section of Settings hides this one, but doesn't remove it. Nothing should listen then.
    const hidden = new ResizeObserver(([entry]) => {
      if (entry?.contentRect.height === 0) test.current?.stop();
    });
    hidden.observe(panel.current);
    return () => {
      hidden.disconnect();
      test.current?.stop();
    };
  }, []);

  const start = () => {
    if (!navigator.mediaDevices)
      return setState({ ...OFF, problem: "This browser can't use a microphone here." });
    // The server listens to one microphone at a time.
    conversation.end();
    test.current = new Test(how, setState);
  };
  return (
    <section
      ref={panel}
      aria-label="Test your microphone"
      className="flex flex-col gap-2 rounded-lg border p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">Test your microphone</h3>
        <Button
          type="button"
          variant="outline"
          onClick={() => (status === "off" ? start() : test.current?.stop())}
        >
          {status === "off" ? <MicIcon /> : <SquareIcon />}
          {status === "off" ? "Start test" : "Stop test"}
        </Button>
      </div>
      {state.problem && (
        <p role="alert" className="text-destructive">
          {state.problem}
        </p>
      )}
      {status === "off" && (
        <p className="text-muted-foreground text-xs">
          Shows what is picked up with the choices above, before you save them. It ends a voice
          chat. The recording stays in this page, and nothing goes into a chat.
        </p>
      )}
      {status === "connecting" && <p className="text-muted-foreground">Connecting...</p>}
      {status === "on" && (
        <>
          <p className="text-muted-foreground text-xs">
            Read this aloud. Then be quiet and let the room make its usual noise.
          </p>
          <blockquote className="border-l-2 pl-3 text-sm">{READ_THIS}</blockquote>
          <Meter level={state.level} limit={state.limit} speech={state.speech} />
          <p className="text-muted-foreground text-xs">
            Only sound louder than the line can count as speech. Sensitivity moves the line.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={playing}
              onClick={() => (recording ? test.current?.finish() : test.current?.record())}
            >
              {recording ? <SquareIcon /> : <CircleIcon />}
              {recording ? "Stop recording" : "Record a clip"}
            </Button>
            {clips &&
              (["raw", "filtered"] as const).map((kind) => (
                <Button
                  key={kind}
                  type="button"
                  variant="outline"
                  disabled={playing}
                  onClick={() => test.current?.play(clips[kind])}
                >
                  <PlayIcon />
                  Play {kind}
                </Button>
              ))}
          </div>
          <p className="text-muted-foreground text-xs">
            {clips && !clips.isRaw
              ? "This browser cleans up the sound anyway, so both clips may be alike."
              : `Up to ${LONGEST_CLIP} seconds, with and without noise suppression, echo cancellation and gain. Record again after a change.`}
          </p>
        </>
      )}
      {state.heard.length > 0 && (
        <ol aria-label="What was heard" className="flex max-h-40 flex-col gap-1 overflow-y-auto">
          {state.heard.map(({ id, text }) => (
            <li key={id} className={cn(!text && "text-muted-foreground italic")}>
              {text || "A sound that counted as speech, without words"}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
