import { useChat } from "@ai-sdk/react";
import {
  AssistantRuntimeProvider,
  AuiIf,
  ComposerPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
} from "@assistant-ui/react";
import { useAISDKRuntime } from "@assistant-ui/react-ai-sdk";
import { DefaultChatTransport, type UIMessage } from "ai";
import { useEffect, useRef, useState } from "react";
import { checkedFetch } from "./api";
import { Markdown } from "./Markdown";

const transport = new DefaultChatTransport<UIMessage>({
  api: "/api/chat",
  fetch: checkedFetch,
  // The server has the history, so send only the newest message. A retry is sent the same way:
  // the server replaces the question if it was saved, and adds it if it never arrived.
  prepareSendMessagesRequest: ({ id, messages }) => ({
    body: { id, trigger: "submit-message", messages: messages.slice(-1) },
  }),
});

function UserMessage() {
  return (
    <MessagePrimitive.Root className="message user">
      <span className="hidden">You said: </span>
      <MessagePrimitive.Parts />
    </MessagePrimitive.Root>
  );
}

function AssistantMessage() {
  return (
    <MessagePrimitive.Root className="message assistant">
      <span className="hidden">Assistant said: </span>
      <div data-reply>
        <MessagePrimitive.Parts components={{ Text: Markdown }} />
      </div>
    </MessagePrimitive.Root>
  );
}

type Props = { id: string; messages: UIMessage[]; onReplied: () => void };

export function Chat({ id, messages, onReplied }: Props) {
  const chat = useChat({ id, messages, transport });
  const runtime = useAISDKRuntime(chat);
  const thread = useRef<HTMLDivElement>(null);
  const [announcement, setAnnouncement] = useState("");

  const busy = chat.status === "submitted" || chat.status === "streaming";
  const wasBusy = useRef(false);
  useEffect(() => {
    if (busy) setAnnouncement("");
    if (wasBusy.current && !busy) {
      onReplied();
      // Screen readers hear the whole reply once, as it reads on the page, not every piece of it.
      const last = thread.current?.querySelector(".message:last-of-type [data-reply]");
      setAnnouncement(last?.textContent ?? "");
    }
    wasBusy.current = busy;
  }, [busy, onReplied]);

  // After a reload the error is gone, but the question still has no answer.
  const unanswered = chat.messages.at(-1)?.role === "user" && "This question has no reply yet.";
  const problem = chat.error ? `The reply failed: ${chat.error.message}` : unanswered;

  function retry() {
    const question = chat.messages.findLast((message) => message.role === "user");
    if (question) chat.regenerate({ messageId: question.id });
  }

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root className="thread" aria-label="Chat" role="region">
        <ThreadPrimitive.Viewport className="viewport" tabIndex={0}>
          <ThreadPrimitive.Empty>
            <p className="empty">What can I help with?</p>
          </ThreadPrimitive.Empty>
          <div ref={thread}>
            <ThreadPrimitive.Messages components={{ UserMessage, AssistantMessage }} />
          </div>
          {chat.status === "submitted" && <p className="waiting">Thinking…</p>}
          {!busy && problem && (
            <p role="alert">
              {problem}{" "}
              <button type="button" onClick={retry}>
                Try again
              </button>
            </p>
          )}
        </ThreadPrimitive.Viewport>
        <ComposerPrimitive.Root className="composer">
          <ComposerPrimitive.Input
            aria-label="Message"
            placeholder="Message"
            autoFocus
            addAttachmentOnPaste={false}
          />
          <AuiIf condition={(state) => !state.thread.isRunning}>
            <ComposerPrimitive.Send>Send</ComposerPrimitive.Send>
          </AuiIf>
          <AuiIf condition={(state) => state.thread.isRunning}>
            <ComposerPrimitive.Cancel>Stop</ComposerPrimitive.Cancel>
          </AuiIf>
        </ComposerPrimitive.Root>
        <p role="status" className="hidden">
          {announcement}
        </p>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
