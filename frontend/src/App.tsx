import { AssistantRuntimeProvider, ThreadPrimitive } from "@assistant-ui/react";
import { AssistantChatTransport, useChatRuntime } from "@assistant-ui/react-ai-sdk";
import { About } from "./About";

const transport = new AssistantChatTransport({ api: "/api/chat" });

// An empty thread with no message box: /api/chat arrives in milestone M1a.
export function App() {
  const runtime = useChatRuntime({ transport });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <main>
        <h1>Personal assistant</h1>
        <ThreadPrimitive.Root>
          <ThreadPrimitive.Viewport>
            <ThreadPrimitive.Empty>
              <p>Chat isn't built yet.</p>
            </ThreadPrimitive.Empty>
          </ThreadPrimitive.Viewport>
        </ThreadPrimitive.Root>
        <About />
      </main>
    </AssistantRuntimeProvider>
  );
}
