import { useAui, useAuiState } from "@assistant-ui/react";
import { useAISDKChat } from "@assistant-ui/react-ai-sdk";
import {
  AudioLinesIcon,
  MicIcon,
  MicOffIcon,
  PhoneOffIcon,
  SettingsIcon,
  VolumeXIcon,
} from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { TooltipIconButton } from "@/components/assistant-ui/elements/tooltip-icon-button";
import { cn } from "@/lib/utils";
import { read } from "../api";
import type { VoiceState as Available, ChatMessages } from "../api-types";
import { preferences } from "../preferences";
import { conversation } from "../voice/conversation";
import { path } from "./runtime";
import { SettingsDialog } from "./SettingsDialog";

const Waveform = lazy(() => import("./Waveform"));

const useConversation = () => useSyncExternalStore(conversation.watch, conversation.state);

/** What is said goes into the open chat like a typed message. */
function useSpokenMessages() {
  const aui = useAui();
  const chat = useAISDKChat();
  useEffect(() => {
    conversation.attach(async (message) => {
      if (message.type === "said") {
        if (aui.thread.getState().isRunning) aui.thread.cancelRun();
        aui.thread.append(message.text);
      } else if (chat && aui.threadListItem.getState().remoteId === message.chat) {
        // The server kept only the part of the reply that was heard.
        await chat.stop();
        const { messages } = await read<ChatMessages>(path(message.chat));
        // The server writes the browser library's own message format.
        chat.setMessages(messages as never);
      }
    });
  }, [aui, chat]);
}

/** Opening a new chat can start a conversation. Loading the page never does. */
function useStartWithVoice(available: boolean | undefined) {
  const chat = useAuiState((s) => s.threadListItem.id);
  const isNew = useAuiState((s) => s.threadListItem.status === "new");
  const before = useRef(chat);
  useEffect(() => {
    if (before.current === chat) return;
    before.current = chat;
    if (isNew && available && preferences().startWithVoice) void conversation.start();
  }, [chat, isNew, available]);
}

/** Esc silences the reply, unless something is open that Esc would close. */
function useEscape(speaking: boolean) {
  useEffect(() => {
    if (!speaking) return;
    const listener = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.isComposing) return;
      if (document.querySelector("[role=dialog], [role=menu], [role=listbox]")) return;
      event.preventDefault();
      event.stopPropagation();
      conversation.hush();
    };
    window.addEventListener("keydown", listener, true);
    return () => window.removeEventListener("keydown", listener, true);
  }, [speaking]);
}

export function VoiceButton() {
  const [available, setAvailable] = useState<boolean>();
  const { status } = useConversation();
  useSpokenMessages();
  useStartWithVoice(available);
  useEscape(status === "speaking");
  useEffect(() => {
    read<Available>("voice").then(
      (voice) => setAvailable(voice.available),
      () => {},
    );
  }, []);
  if (status !== "off") return null;
  return (
    <TooltipIconButton
      variant="default"
      tooltip="Start voice chat"
      data-voice-button
      aria-keyshortcuts="Alt+Shift+V"
      disabled={!available}
      title={
        available === false
          ? "Voice needs its speech models on the server: scripts/get-speech-models.sh"
          : undefined
      }
      onClick={conversation.start}
      className="size-7 rounded-full disabled:pointer-events-auto"
    >
      <AudioLinesIcon />
    </TooltipIconButton>
  );
}

const STATUS = {
  off: "",
  connecting: "Connecting...",
  listening: "Listening",
  speaking: "Speaking",
};

function Timer({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const ticking = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(ticking);
  }, []);
  const seconds = Math.max(0, Math.floor((now - since) / 1000));
  return (
    <span role="timer" className="text-muted-foreground text-sm tabular-nums">
      {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
    </span>
  );
}

/** The start button is gone once pressed, so the keyboard goes on from here. */
const takeFocus = (button: HTMLButtonElement | null) => {
  if (document.activeElement === document.body) button?.focus();
};

/** Made of assistant-ui's buttons. Its own voice control keeps the chat's replies out of the call. */
export function VoiceBar() {
  const { status, muted, since, problem } = useConversation();
  const [settings, setSettings] = useState(false);
  if (status === "off")
    return (
      problem && (
        <p role="alert" className="text-destructive border-b px-4 py-3 text-sm">
          {problem}
        </p>
      )
    );
  const connecting = status === "connecting";
  const client = conversation.client();
  return (
    <section
      aria-label="Voice conversation"
      className="flex min-h-11 items-center gap-2 border-b px-4"
    >
      <img src="/icon.svg" alt="" className="size-5" />
      {!connecting && client && (
        <span aria-hidden className="motion-reduce:hidden">
          <Suspense>
            <Waveform client={client} />
          </Suspense>
        </span>
      )}
      <span className={cn("text-muted-foreground text-sm", !connecting && "sr-only")}>
        {muted && status === "listening" ? "Muted" : STATUS[status]}
      </span>
      {since && <Timer since={since} />}
      <span className="flex-1" />
      {status === "speaking" && (
        <TooltipIconButton tooltip="Stop speaking" onClick={conversation.hush}>
          <VolumeXIcon />
        </TooltipIconButton>
      )}
      <TooltipIconButton tooltip="Settings" onClick={() => setSettings(true)}>
        <SettingsIcon />
      </TooltipIconButton>
      {!connecting && (
        <TooltipIconButton
          tooltip={muted ? "Unmute" : "Mute"}
          onClick={() => conversation.mute(!muted)}
        >
          {muted ? <MicOffIcon /> : <MicIcon />}
        </TooltipIconButton>
      )}
      <TooltipIconButton
        ref={takeFocus}
        variant="destructive"
        tooltip="End voice chat"
        data-voice-button
        aria-keyshortcuts="Alt+Shift+V"
        onClick={conversation.end}
        className="size-7 rounded-full"
      >
        <PhoneOffIcon />
      </TooltipIconButton>
      <SettingsDialog open={settings} onOpenChange={setSettings} />
    </section>
  );
}
