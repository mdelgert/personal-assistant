import { useAui } from "@assistant-ui/react";
import { useAISDKChat } from "@assistant-ui/react-ai-sdk";
import { MicIcon, MicOffIcon, PhoneOffIcon } from "lucide-react";
import { useEffect, useState, useSyncExternalStore } from "react";
import { TooltipIconButton } from "@/components/assistant-ui/elements/tooltip-icon-button";
import { cn } from "@/lib/utils";
import { read } from "../api";
import type { VoiceState as Available, ChatMessages } from "../api-types";
import { conversation } from "../voice/conversation";
import { path } from "./runtime";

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

export function VoiceButton({ className }: { className: string }) {
  const [available, setAvailable] = useState<boolean>();
  const { status } = useConversation();
  useSpokenMessages();
  useEffect(() => {
    read<Available>("voice").then(
      (voice) => setAvailable(voice.available),
      () => {},
    );
  }, []);
  const on = status !== "off";
  const label = on ? "End voice conversation" : "Start voice conversation";
  return (
    <button
      type="button"
      disabled={!available}
      aria-label={label}
      title={
        available === false
          ? "Voice needs its speech models on the server: scripts/get-speech-models.sh"
          : label
      }
      onClick={on ? conversation.end : conversation.start}
      className={cn(className, on && "text-destructive hover:text-destructive")}
    >
      {on ? <PhoneOffIcon className="size-4" /> : <MicIcon className="size-4" />}
    </button>
  );
}

const STATUS = {
  off: "",
  connecting: "Connecting...",
  listening: "Listening",
  speaking: "Speaking",
};

/** Looks like assistant-ui's voice control. Theirs keeps the chat's own replies out of the call. */
export function VoiceBar() {
  const { status, muted, problem } = useConversation();
  if (status === "off")
    return (
      problem && (
        <p role="alert" className="text-destructive border-b px-4 py-3 text-sm">
          {problem}
        </p>
      )
    );
  return (
    <section
      aria-label="Voice conversation"
      className="flex min-h-11 items-center gap-2 border-b px-4"
    >
      <span
        className={cn(
          "size-2.5 shrink-0 rounded-full transition-all duration-300",
          status === "connecting"
            ? "animate-pulse bg-amber-500 motion-reduce:animate-none"
            : muted
              ? "bg-destructive"
              : "bg-green-500",
        )}
      />
      <span className="text-muted-foreground text-sm">
        {muted && status === "listening" ? "Muted" : STATUS[status]}
      </span>
      {status !== "connecting" && (
        <TooltipIconButton
          tooltip={muted ? "Unmute" : "Mute"}
          className="ml-auto"
          onClick={() => conversation.mute(!muted)}
        >
          {muted ? <MicOffIcon /> : <MicIcon />}
        </TooltipIconButton>
      )}
    </section>
  );
}
