import {
  AssistantRuntimeProvider,
  type FeedbackAdapter,
  type RemoteThreadListAdapter,
  type SuggestionAdapter,
  type ThreadHistoryAdapter,
  type ThreadMessage,
  useAui,
  useRemoteThreadListRuntime,
} from "@assistant-ui/react";
import { AssistantChatTransport, useChatRuntime } from "@assistant-ui/react-ai-sdk";
import { lastAssistantMessageIsCompleteWithApprovalResponses, type UIMessage } from "ai";
import { createAssistantStream } from "assistant-stream";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { ApiError, api, checkedFetch, read } from "../api";
import type { ChatMessages, ChatSummary, Suggestions } from "../api-types";
import { conversation } from "../voice/conversation";
import { partsOf, useAttachments } from "./attachments";
import { onProgress } from "./progress";
import { onQuestion } from "./questions";
import { speech } from "./speech";

const TITLE_LENGTH = 60;
export const path = (id: string) => `chats/${encodeURIComponent(id)}`;

const toThread = (chat: ChatSummary) => ({
  remoteId: chat.id,
  status: chat.archived ? ("archived" as const) : ("regular" as const),
  title: chat.title,
  lastMessageAt: new Date(chat.updated_at),
  custom: { ...(chat.pinned && { pinned: "true" }), ...(chat.model && { model: chat.model }) },
});

const textOf = (message: ThreadMessage) =>
  message.content.map((part) => (part.type === "text" ? part.text : "")).join(" ");

const threadList: RemoteThreadListAdapter = {
  list: async () => ({ threads: (await read<ChatSummary[]>("chats")).map(toThread) }),
  fetch: async (id) => {
    const chat = (await read<ChatSummary[]>("chats")).find((each) => each.id === id);
    if (!chat) throw new ApiError(404, "This chat doesn't exist");
    return toThread(chat);
  },
  rename: async (id, title) => void (await api(path(id), { title }, "PATCH")),
  archive: async (id) => void (await api(path(id), { archived: true }, "PATCH")),
  unarchive: async (id) => void (await api(path(id), { archived: false }, "PATCH")),
  updateCustom: async (id, custom) =>
    void (await api(path(id), { pinned: custom?.pinned === "true" }, "PATCH")),
  delete: async (id) => void (await api(path(id), undefined, "DELETE")),
  // The server saves a chat with its first message, under the id chosen here.
  initialize: async () => ({ remoteId: crypto.randomUUID() }),
  // The server names a chat the same way when it saves the first reply.
  generateTitle: async (_, messages) =>
    createAssistantStream((controller) => {
      const first = messages.find((message) => message.role === "user");
      const text = first ? textOf(first).split(/\s+/).filter(Boolean).join(" ") : "";
      const names = first?.attachments?.filter(({ type }) => type !== "image") ?? [];
      const title = text.length > TITLE_LENGTH ? `${text.slice(0, TITLE_LENGTH)}…` : text;
      controller.appendText(title || names.map(({ name }) => name).join(" ") || "New chat");
    }),
};

const transport = new AssistantChatTransport<UIMessage>({
  api: "/api/chat",
  fetch: checkedFetch,
  // The server has the history, so send only the newest message. Asking again sends the same
  // message, and the server replaces the answer it had.
  prepareSendMessagesRequest: ({ id, messages, body }) => ({
    body: {
      id,
      trigger: "submit-message",
      messages: messages.slice(-1),
      model: (body?.config as { modelName?: string } | undefined)?.modelName,
      // The reply is also read aloud while a voice conversation is open.
      voice: conversation.id(),
      // For the clock tool. JavaScript counts the minutes the other way round.
      zone: {
        name: Intl.DateTimeFormat().resolvedOptions().timeZone,
        minutes: -new Date().getTimezoneOffset(),
      },
    },
  }),
});

/** Everything about one chat that lives on the server. `chatId` is undefined until it is saved. */
function adaptersFor(chatId: () => string | undefined) {
  const history: ThreadHistoryAdapter = {
    load: async () => ({ messages: [] }),
    append: async () => {},
    withFormat: () => ({
      async load() {
        const id = chatId();
        if (!id) return { messages: [] };
        const { messages } = await read<ChatMessages>(path(id));
        return {
          messages: messages.map((message, index) => ({
            parentId: (messages[index - 1]?.id as string | undefined) ?? null,
            // The server writes the browser library's own message format.
            message: message as never,
          })),
        };
      },
      // The server saves each message itself.
      async append() {},
    }),
  };
  const feedback: FeedbackAdapter = {
    submit: ({ message, type }) => {
      const id = chatId();
      // The thumb stays marked if this fails. It isn't worth interrupting anyone for.
      if (id)
        api(`${path(id)}/feedback`, { reply_id: message.id, rating: type }, "PUT").catch(() => {});
    },
  };
  const suggestion: SuggestionAdapter = {
    async generate({ signal }) {
      const id = chatId();
      if (!id) return [];
      try {
        const init = { method: "POST", ...(signal && { signal }) };
        const response = await checkedFetch(`/api/${path(id)}/suggestions`, init);
        const { suggestions }: Suggestions = await response.json();
        return suggestions.map((prompt) => ({ prompt }));
      } catch {
        return [];
      }
    },
  };
  return { history, feedback, suggestion, speech };
}

function useThread() {
  const aui = useAui();
  const saved = useMemo(() => adaptersFor(() => aui.threadListItem.getState().remoteId), [aui]);
  const attachments = useAttachments();
  const adapters = useMemo(() => ({ ...saved, attachments }), [saved, attachments]);
  return useChatRuntime({
    transport,
    adapters,
    onData: (part) => {
      onProgress(part);
      onQuestion(part);
    },
    // Every waiting tool call has its answer, so the reply can go on.
    sendAutomaticallyWhen: lastAssistantMessageIsCompleteWithApprovalResponses,
    // An edited message keeps its id, which tells the server to replace it and what followed.
    toCreateMessage: (message) =>
      ({
        ...(message.sourceId && { id: message.sourceId }),
        role: message.role,
        parts: partsOf(message),
      }) as never,
  });
}

export const chatInAddress = () => new URLSearchParams(location.search).get("chat") ?? undefined;

export function ChatRuntime({ children }: { children: ReactNode }) {
  // Signing out ends it too.
  useEffect(() => conversation.end, []);
  const [threadId, setThreadId] = useState(chatInAddress);
  useEffect(() => {
    const follow = () => setThreadId(chatInAddress());
    addEventListener("popstate", follow);
    return () => removeEventListener("popstate", follow);
  }, []);
  const runtime = useRemoteThreadListRuntime({
    runtimeHook: useThread,
    adapter: threadList,
    threadId,
    onThreadIdChange: (id) => {
      if (id !== chatInAddress())
        history.pushState(null, "", id ? `/?chat=${encodeURIComponent(id)}` : "/");
      setThreadId(id);
    },
  });
  return <AssistantRuntimeProvider runtime={runtime}>{children}</AssistantRuntimeProvider>;
}
