"use client";

import {
  ActionBarMorePrimitive,
  ActionBarPrimitive,
  AuiIf,
  useAuiState,
} from "@assistant-ui/react";
import {
  CheckIcon,
  CopyIcon,
  DownloadIcon,
  MoreHorizontalIcon,
  RefreshCwIcon,
  SquareIcon,
  ThumbsDownIcon,
  ThumbsUpIcon,
  Volume2Icon,
} from "lucide-react";
import { type ReactNode, useSyncExternalStore } from "react";
import { MessageTiming } from "@/components/assistant-ui/elements/message-timing.aui";
import { cn } from "@/lib/utils";
import { Made } from "./Made";
import { canSpeak, onSpeechChange } from "./speech";
import { actionButtonClass, menuContentClass, menuItemClass } from "./styles";

function Feedback(): ReactNode {
  const rating = useAuiState((s) => s.message.metadata?.submittedFeedback?.type);
  return (
    <>
      <ActionBarPrimitive.FeedbackPositive
        disabled={rating !== undefined}
        aria-label={rating === "positive" ? "Positive feedback submitted" : "Good response"}
        className={cn(actionButtonClass, rating === "positive" && "text-foreground")}
      >
        <ThumbsUpIcon className="size-4" />
      </ActionBarPrimitive.FeedbackPositive>
      <ActionBarPrimitive.FeedbackNegative
        disabled={rating !== undefined}
        aria-label={rating === "negative" ? "Negative feedback submitted" : "Bad response"}
        className={cn(actionButtonClass, rating === "negative" && "text-foreground")}
      >
        <ThumbsDownIcon className="size-4" />
      </ActionBarPrimitive.FeedbackNegative>
    </>
  );
}

export function AssistantActionBar(): ReactNode {
  const speech = useSyncExternalStore(onSpeechChange, canSpeak);

  return (
    <ActionBarPrimitive.Root
      hideWhenRunning
      autohide="not-last"
      className="flex flex-wrap items-center gap-x-1.5"
    >
      <ActionBarPrimitive.Copy aria-label="Copy response" className={actionButtonClass}>
        <AuiIf condition={(s) => s.message.isCopied}>
          <CheckIcon className="size-4" />
        </AuiIf>
        <AuiIf condition={(s) => !s.message.isCopied}>
          <CopyIcon className="size-4" />
        </AuiIf>
      </ActionBarPrimitive.Copy>
      <Feedback />
      <AuiIf condition={(s) => s.thread.capabilities.speech && s.message.speech == null}>
        <ActionBarPrimitive.Speak
          aria-label="Read aloud"
          disabled={!speech}
          title={
            speech
              ? undefined
              : "Voice needs its speech models on the server: scripts/get-speech-models.sh"
          }
          className={actionButtonClass}
        >
          <Volume2Icon className="size-4" />
        </ActionBarPrimitive.Speak>
      </AuiIf>
      <AuiIf condition={(s) => s.message.speech != null}>
        <ActionBarPrimitive.StopSpeaking
          aria-label="Stop reading"
          className={cn(actionButtonClass, "text-foreground")}
        >
          <SquareIcon className="size-3.5 fill-current" />
        </ActionBarPrimitive.StopSpeaking>
      </AuiIf>
      <ActionBarPrimitive.Reload aria-label="Regenerate response" className={actionButtonClass}>
        <RefreshCwIcon className="size-4" />
      </ActionBarPrimitive.Reload>
      {/* A modal menu locks scrolling with a style tag, which the page's security policy blocks. */}
      <ActionBarMorePrimitive.Root modal={false}>
        <ActionBarMorePrimitive.Trigger asChild>
          <button
            type="button"
            aria-label="More actions"
            className={cn(actionButtonClass, "data-[state=open]:text-foreground")}
          >
            <MoreHorizontalIcon className="size-4" />
          </button>
        </ActionBarMorePrimitive.Trigger>
        <ActionBarMorePrimitive.Content
          side="bottom"
          align="start"
          sideOffset={6}
          className={menuContentClass}
        >
          <ActionBarPrimitive.ExportMarkdown asChild>
            <ActionBarMorePrimitive.Item className={menuItemClass}>
              <DownloadIcon className="size-3.5" />
              Export as Markdown
            </ActionBarMorePrimitive.Item>
          </ActionBarPrimitive.ExportMarkdown>
        </ActionBarMorePrimitive.Content>
      </ActionBarMorePrimitive.Root>
      <MessageTiming
        side="bottom"
        className="text-muted-foreground hover:text-foreground ms-1 rounded-none p-1 text-[12px] hover:bg-transparent"
      />
      <Made />
    </ActionBarPrimitive.Root>
  );
}
