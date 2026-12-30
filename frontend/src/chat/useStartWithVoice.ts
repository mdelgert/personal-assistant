import { useAuiState } from "@assistant-ui/react";
import { useEffect, useRef } from "react";
import { preferences } from "../preferences";
import { conversation } from "../voice/conversation";
import { chatInAddress } from "./runtime";

/** Long enough for a slow sound card. Sound that starts later just waits for a click. */
const SOUND_STARTS_WITHIN = 1000;

/** Most browsers hold sound back on a page that nobody has clicked yet. */
async function soundAllowed() {
  if (navigator.userActivation.hasBeenActive) return true;
  const probe = new AudioContext();
  const allowed = await Promise.race([
    probe.resume().then(() => true),
    new Promise<boolean>((resolve) => setTimeout(resolve, SOUND_STARTS_WITHIN, false)),
  ]);
  void probe.close();
  return allowed;
}

/** Answers at the first of these events after which `ready` is true, or never once cancelled. */
function until(events: string[], ready: () => boolean, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const check = () => {
      if (ready()) resolve();
    };
    for (const event of events) document.addEventListener(event, check, { signal, capture: true });
    check();
  });
}

/** Opening a new chat starts a conversation, if the owner wants that. So does loading the page. */
export function useStartWithVoice(available: boolean | undefined) {
  const chat = useAuiState((s) => s.threadListItem.id);
  const isNew = useAuiState((s) => s.threadListItem.status === "new");
  /** The last chat this was decided for. Each gets one chance. */
  const decided = useRef<string>(undefined);
  useEffect(() => {
    if (decided.current === chat || available === undefined) return;
    // The page was loaded with a saved chat, which is still being opened.
    if (decided.current === undefined && isNew && chatInAddress()) return;
    // Without a safe connection the browser has no microphone to offer.
    if (!isNew || !available || !navigator.mediaDevices || !preferences().startWithVoice) {
      decided.current = chat;
      return;
    }
    const over = new AbortController();
    const start = async () => {
      await until(["visibilitychange"], () => !document.hidden, over.signal);
      if (!(await soundAllowed())) {
        const events = ["click", "keydown", "keyup"];
        await until(events, () => navigator.userActivation.hasBeenActive, over.signal);
        // That click may have opened another chat.
        await new Promise((resolve) => setTimeout(resolve));
      }
      if (over.signal.aborted) return;
      decided.current = chat;
      void conversation.start();
    };
    void start();
    return () => over.abort();
  }, [chat, isNew, available]);
}
