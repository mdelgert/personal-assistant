import type { PipecatClient, RTVIEventCallbacks } from "@pipecat-ai/client-js";
import type { Tuning } from "../api-types";
import type { Sound } from "./sound";

/** Why a microphone or a connection didn't open, for the owner. */
export function whyNot(error: unknown, otherwise = "The voice conversation could not start.") {
  switch (error instanceof DOMException ? error.name : "") {
    case "NotAllowedError":
      return "The browser blocked the microphone. Allow it for this page, then try again.";
    case "NotFoundError":
      return "No microphone was found.";
    case "NotReadableError":
      return "The microphone is in use by another program.";
    default:
      return otherwise;
  }
}

/** Opens the microphone and a connection to the server. Closing `sound` meanwhile gives it up. */
export async function dial(call: {
  path: string;
  id: string;
  how: Partial<Tuning>;
  sound: Sound;
  unplugged: () => void;
  /** Called with the client before it connects. */
  made: (client: PipecatClient) => void;
  callbacks: RTVIEventCallbacks;
}) {
  const { sound, how } = call;
  const [pipecat, { WebSocketTransport }] = await Promise.all([
    import("@pipecat-ai/client-js"),
    import("@pipecat-ai/websocket-transport"),
    sound.open(how, call.unplugged),
  ]);
  if (sound.closed) return;
  pipecat.setAboutClient({ library: "personal-assistant" });
  const client = new pipecat.PipecatClient({
    transport: new WebSocketTransport({ mediaManager: sound }),
    callbacks: call.callbacks,
  });
  call.made(client);
  const address = new URL(`/api/${call.path}?id=${call.id}`, location.href);
  for (const [name, value] of Object.entries(how)) address.searchParams.set(name, String(value));
  address.protocol = address.protocol.replace("http", "ws");
  await client.connect({ wsUrl: address.href });
}
