import { ActionBarPrimitive, AuiIf, MessagePrimitive } from "@assistant-ui/react";
import { PencilIcon } from "lucide-react";
import { UserMessageAttachments } from "@/components/assistant-ui/elements/attachment.aui";
import { AssistantActionBar } from "./ActionBar";
import { Made } from "./Made";
import { MarkdownText } from "./MarkdownText";
import { actionButtonClass } from "./styles";
import { ToolCall } from "./ToolCall";

/** The mark the demo shows while the model has written nothing yet. */
function Thinking() {
  return (
    <div className="my-1 flex items-baseline gap-2 font-mono text-[12px] [font-variant-ligatures:none]">
      <span aria-hidden className="inline-block shrink-0 text-blue-500">
        {">"}
      </span>
      <span className="text-muted-foreground min-w-0 flex-1 truncate">
        <span className="shimmer motion-reduce:animate-none">thinking</span>
      </span>
    </div>
  );
}

export function UserMessage() {
  return (
    <MessagePrimitive.Root
      data-role="user"
      className="animate-in fade-in slide-in-from-bottom-1 mx-auto flex w-full max-w-(--thread-max-width) flex-col items-end duration-150"
    >
      <span className="sr-only">You said: </span>
      <div className="mb-1.5 has-[>:empty]:hidden">
        <UserMessageAttachments />
      </div>
      <div className="relative max-w-[80%]">
        <div className="peer bg-muted rounded-thread px-4 py-2 text-[15px] wrap-break-word whitespace-pre-wrap empty:hidden">
          <MessagePrimitive.Parts />
        </div>
        <ActionBarPrimitive.Root
          hideWhenRunning
          autohide="not-last"
          className="absolute start-0 top-1/2 -translate-x-full -translate-y-1/2 flex items-center pe-1.5 peer-empty:hidden"
        >
          <Made />
          <ActionBarPrimitive.Edit aria-label="Edit message" className={actionButtonClass}>
            <PencilIcon className="size-4" />
          </ActionBarPrimitive.Edit>
        </ActionBarPrimitive.Root>
      </div>
    </MessagePrimitive.Root>
  );
}

export function AssistantMessage() {
  return (
    <MessagePrimitive.Root
      data-role="assistant"
      className="animate-in fade-in slide-in-from-bottom-1 mx-auto w-full max-w-(--thread-max-width) duration-150"
    >
      <span className="sr-only">Assistant said: </span>
      <div data-reply className="text-[15px] leading-relaxed wrap-break-word empty:hidden">
        <MessagePrimitive.Parts
          components={{ Text: MarkdownText, tools: { Fallback: ToolCall } }}
        />
      </div>
      <AuiIf condition={(s) => s.message.status?.type === "running" && !s.message.content.length}>
        <Thinking />
      </AuiIf>
      <div className="mt-2 flex items-center gap-1.5 empty:hidden">
        <AuiIf condition={(s) => hasText(s.message)}>
          <AssistantActionBar />
        </AuiIf>
      </div>
    </MessagePrimitive.Root>
  );
}

function hasText(message: { content: readonly { type: string; text?: string }[] }) {
  return message.content.some((part) => part.type === "text" && part.text?.trim());
}
