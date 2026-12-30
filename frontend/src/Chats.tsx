import type { UIMessage } from "ai";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "./api";
import type { ChatMessages, ChatSummary } from "./api-types";
import { Chat } from "./Chat";

type Opened = { id: string; messages: UIMessage[] };

const address = (id: string) => `/?chat=${encodeURIComponent(id)}`;

async function readChats(): Promise<ChatSummary[]> {
  return (await api("chats")).json();
}

/** The chat in the address bar, or else the most recent one, or else a new one. */
async function openChat(chats: ChatSummary[]): Promise<Opened> {
  const asked = new URLSearchParams(location.search).get("chat");
  const id = asked || chats[0]?.id || crypto.randomUUID();
  if (!asked) history.replaceState(null, "", address(id));
  try {
    const saved: ChatMessages = await (await api(`chats/${encodeURIComponent(id)}`)).json();
    return { id, messages: saved.messages as unknown as UIMessage[] };
  } catch (reason) {
    // A new chat is saved with its first message.
    if (reason instanceof ApiError && reason.status === 404) return { id, messages: [] };
    throw reason;
  }
}

export function Chats() {
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [opened, setOpened] = useState<Opened>();
  const [error, setError] = useState("");
  const [newId] = useState(() => crypto.randomUUID());

  const load = useCallback(async () => {
    setError("");
    try {
      const all = await readChats();
      setChats(all);
      setOpened(await openChat(all));
    } catch (reason) {
      setError((reason as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // The list isn't worth an error message of its own: the chat already shows one.
  const refresh = useCallback(() => {
    readChats().then(setChats, () => {});
  }, []);

  // Plain links keep the back button and opening in a new tab working.
  return (
    <div className="chats">
      <nav aria-label="Chats">
        <a className="new" href={address(newId)}>
          New chat
        </a>
        <ul>
          {chats.map((chat) => (
            <li key={chat.id}>
              <a href={address(chat.id)} aria-current={chat.id === opened?.id ? "page" : undefined}>
                {chat.title}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      {error && (
        <p role="alert">
          {error}{" "}
          <button type="button" onClick={load}>
            Try again
          </button>
        </p>
      )}
      {opened && <Chat key={opened.id} {...opened} onReplied={refresh} />}
    </div>
  );
}
