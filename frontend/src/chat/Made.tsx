import { useAuiState } from "@assistant-ui/react";

/** When a message was written and, for a reply, by which model. */
export function Made() {
  const about = useAuiState((s) => s.message.metadata?.custom) as
    | { at?: string; model?: string }
    | undefined;
  const created = useAuiState((s) => s.message.createdAt);
  // The server says it only for saved messages.
  const at = about?.at ? new Date(about.at) : created;
  if (!at) return null;
  const today = at.toDateString() === new Date().toDateString();
  const shown = at.toLocaleString([], {
    ...(!today && { dateStyle: "medium" }),
    timeStyle: "short",
  });
  return (
    <span className="text-muted-foreground max-w-full truncate px-1 text-[12px]">
      <time dateTime={at.toISOString()} title={at.toLocaleString()}>
        {shown}
      </time>
      {about?.model && <span data-model> · {about.model}</span>}
    </span>
  );
}
