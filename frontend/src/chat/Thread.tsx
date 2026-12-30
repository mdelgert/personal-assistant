import {
  type AssistantState,
  AuiIf,
  ThreadPrimitive,
  useAui,
  useAuiState,
} from "@assistant-ui/react";
import { useAISDKError } from "@assistant-ui/react-ai-sdk";
import { ArrowDownIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { conversation } from "../voice/conversation";
import { Composer, EditComposer } from "./Composer";
import { Greeting } from "./Greeting";
import { AssistantMessage, UserMessage } from "./Messages";
import { FollowUps, Suggestions } from "./Suggestions";
import { ToolNamesProvider } from "./ToolCall";

const isNewChatView = (s: AssistantState) =>
  s.thread.messages.length === 0 && (!s.thread.isLoading || s.threads.isLoading);

const isHistoryLoadingView = (s: AssistantState) =>
  s.thread.messages.length === 0 &&
  s.thread.isLoading &&
  !s.thread.isDisabled &&
  !s.threads.isLoading;

/** Says why there is no reply. After a reload the reason is gone, but there is still no reply. */
function Problem() {
  const aui = useAui();
  const error = useAISDKError();
  const running = useAuiState((s) => s.thread.isRunning);
  const question = useAuiState((s) => s.thread.messages.findLast((m) => m.role === "user")?.id);
  const unanswered = useAuiState((s) => s.thread.messages.at(-1)?.role === "user");
  if (running || !question || (!error && !unanswered)) return null;
  return (
    <div
      role="alert"
      className="border-destructive/60 text-destructive mx-auto flex w-full max-w-(--thread-max-width) flex-wrap items-baseline gap-x-3 border-l-2 pl-3 text-[13px]"
    >
      {error ? `The reply failed: ${error.message}` : "This question has no reply yet."}
      <button
        type="button"
        onClick={() => aui.thread.startRun({ parentId: question })}
        className="text-foreground cursor-pointer underline underline-offset-2"
      >
        Try again
      </button>
    </div>
  );
}

/** Screen readers hear the whole reply once, as it reads on the page, not every piece of it. */
function Announcement() {
  const [text, setText] = useState("");
  const running = useAuiState((s) => s.thread.isRunning);
  const chat = useAuiState((s) => s.threadListItem.id);
  const was = useRef({ running: false, chat });
  useEffect(() => {
    const before = was.current;
    was.current = { running, chat };
    if (running) setText("");
    // The reply is being read aloud already.
    if (conversation.id()) return;
    if (running || !before.running || before.chat !== chat) return;
    // The page is still typing out the end of the reply when the last of it has arrived.
    const wait = setInterval(() => {
      const reply = [...document.querySelectorAll("[data-reply]")].at(-1);
      if (reply?.querySelector("[data-status=running]")) return;
      clearInterval(wait);
      const heard = reply?.cloneNode(true) as Element | undefined;
      // What a finished tool call was given and said is there to open, not to be read out.
      for (const extra of heard?.querySelectorAll("details") ?? []) extra.remove();
      setText(heard?.textContent ?? "");
    }, 100);
    return () => clearInterval(wait);
  }, [running, chat]);
  return (
    <p role="status" className="sr-only">
      {text}
    </p>
  );
}

export function Thread() {
  const isEmpty = useAuiState(isNewChatView);

  return (
    <ThreadPrimitive.Root aria-label="Chat" role="region" className="flex h-full flex-col">
      <ThreadPrimitive.Viewport
        turnAnchor="top"
        className={cn(
          // The gutter is reserved whether or not a scrollbar is showing, so the thread and its
          // composer do not shift sideways on the first reply that overflows.
          "relative flex flex-1 [scrollbar-gutter:stable_both-edges] flex-col overflow-y-auto px-4 pt-6 md:px-6",
          isEmpty && "justify-center",
        )}
      >
        <AuiIf condition={isNewChatView}>
          <Greeting />
        </AuiIf>
        <AuiIf condition={isHistoryLoadingView}>
          <div className="animate-in fade-in fill-mode-both mx-auto flex w-full max-w-(--thread-max-width) flex-col gap-y-6 [animation-delay:150ms] [animation-duration:200ms]">
            <span className="sr-only">Loading conversation</span>
            <Skeleton className="rounded-thread ml-auto h-9 w-2/5 motion-reduce:animate-none" />
            <div className="flex flex-col gap-y-2">
              <Skeleton className="h-4 w-11/12 motion-reduce:animate-none" />
              <Skeleton className="h-4 w-4/5 motion-reduce:animate-none" />
              <Skeleton className="h-4 w-3/5 motion-reduce:animate-none" />
            </div>
          </div>
        </AuiIf>

        <div className="mb-12 flex flex-col gap-y-6 empty:hidden">
          <ToolNamesProvider>
            <ThreadPrimitive.Messages>
              {({ message }) => {
                if (message.composer.isEditing) return <EditComposer />;
                if (message.role === "user") return <UserMessage />;
                if (message.role === "assistant") return <AssistantMessage />;
                return null;
              }}
            </ThreadPrimitive.Messages>
          </ToolNamesProvider>
          <Problem />
        </div>

        <ThreadPrimitive.ViewportFooter
          className={cn(
            "bg-background mx-auto flex w-full max-w-(--thread-max-width) flex-col gap-3 overflow-visible pb-5",
            !isEmpty && "sticky bottom-0 mt-auto",
          )}
        >
          <ThreadPrimitive.ScrollToBottom asChild>
            <button
              type="button"
              aria-label="Scroll to bottom"
              className="border-foreground/10 bg-background hover:border-foreground/25 rounded-control absolute -top-11 z-10 grid size-8 place-items-center self-center border transition-colors disabled:invisible"
            >
              <ArrowDownIcon className="size-4" />
            </button>
          </ThreadPrimitive.ScrollToBottom>
          <FollowUps />
          <Composer />
          <AuiIf condition={isNewChatView}>
            <Suggestions />
          </AuiIf>
        </ThreadPrimitive.ViewportFooter>
      </ThreadPrimitive.Viewport>
      <Announcement />
    </ThreadPrimitive.Root>
  );
}
