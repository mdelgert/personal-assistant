import { AssistantRuntimeProvider, ThreadPrimitive } from "@assistant-ui/react";
import { AssistantChatTransport, useChatRuntime } from "@assistant-ui/react-ai-sdk";

const transport = new AssistantChatTransport({ api: "/api/chat" });

// An empty thread with no message box until /api/chat exists.
export function Chat() {
  const runtime = useChatRuntime({ transport });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root>
        <ThreadPrimitive.Viewport>
          <ThreadPrimitive.Empty>
            <p>Chat isn't built yet.</p>
          </ThreadPrimitive.Empty>
        </ThreadPrimitive.Viewport>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
