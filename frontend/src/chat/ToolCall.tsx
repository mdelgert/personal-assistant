import { type ToolCallMessagePartProps, useAuiState } from "@assistant-ui/react";
import { WrenchIcon } from "lucide-react";
import { createContext, type ReactNode, useContext, useEffect, useRef, useState } from "react";
import { ApprovalCard } from "@/components/assistant-ui/elements/approval-card";
import { cn } from "@/lib/utils";
import { read } from "../api";
import type { Approval, ToolInfo } from "../api-types";
import { useProgress } from "./progress";
import { Question } from "./Question";
import { useQuestion } from "./questions";
import { splitResult } from "./toolResult";
import { chooseSetting, readTools } from "./useTools";

const ToolNames = createContext<ToolInfo[]>([]);

/** Lets a tool call show the tool's own title instead of the name the model uses. */
export function ToolNamesProvider({ children }: { children: ReactNode }) {
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const running = useAuiState((s) => s.thread.isRunning);
  useEffect(() => {
    // Without the list the model's names are shown.
    if (!running) readTools().then(setTools, () => {});
  }, [running]);
  return <ToolNames value={tools}>{children}</ToolNames>;
}

const asText = (value: unknown) =>
  typeof value === "string" ? value : JSON.stringify(value, null, 2);

const detailsOf = (args: Record<string, unknown>) =>
  Object.entries(args ?? {}).map(([label, value]) => ({ label, value: asText(value) }));

type Request = "loading" | "closed" | Approval;

/** Asks the owner about one call. The server decides what may be offered, and checks the answer. */
function Prompt({ toolCallId, args, tool, name, answer }: PromptProps) {
  const chat = useAuiState((s) => s.threadListItem.remoteId);
  const [question, setQuestion] = useState<Request>("loading");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!chat) return;
    read<Approval[]>(`chats/${encodeURIComponent(chat)}/approvals`).then(
      (open) => setQuestion(open.find((each) => each.call_id === toolCallId) ?? "closed"),
      (reason: Error) => setError(reason.message),
    );
  }, [chat, toolCallId]);

  if (question === "closed")
    return (
      <p className="text-muted-foreground my-1 text-[13px]">
        {name}: this request has closed, and nothing was done. Send a message to go on.
      </p>
    );
  const open = question === "loading" ? undefined : question;
  const always = async (approval: Approval) => {
    try {
      const was = "needs_approval"; // The only setting that offers this.
      await chooseSetting([{ ...approval, name: approval.tool, setting: was }], "always_allow");
      answer(true);
    } catch (reason) {
      setError((reason as Error).message);
    }
  };
  return (
    <>
      <ApprovalCard
        className="my-2"
        state="request"
        title={name}
        subtitle={
          tool ? `From ${tool.server}. It waits for your answer.` : "Waits for your answer."
        }
        description={tool?.description}
        details={detailsOf(args)}
        icon={<WrenchIcon className="size-4" />}
        variant={tool?.hints.destructive ? "destructive" : "default"}
        onDeny={() => answer(false)}
        onAllowOnce={open && (() => answer(true))}
        onAlwaysAllow={open?.offer_always ? () => always(open) : undefined}
      />
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
    </>
  );
}

type PromptProps = {
  toolCallId: string;
  args: Record<string, unknown>;
  tool: ToolInfo | undefined;
  name: string;
  answer: (approved: boolean) => void;
};

/** Seconds from start to end, as seen here. Gone after a reload, like the progress. */
function useDuration(working: boolean) {
  const started = useRef<number>(undefined);
  const [seconds, setSeconds] = useState<number>();
  useEffect(() => {
    if (working) started.current ??= performance.now();
    else if (started.current !== undefined) {
      setSeconds((performance.now() - started.current) / 1000);
      started.current = undefined;
    }
  }, [working]);
  return seconds;
}

export function ToolCall(props: ToolCallMessagePartProps) {
  const { toolName, toolCallId, args, result, isError, status, approval, respondToApproval } =
    props;
  const tool = useContext(ToolNames).find((each) => each.model_name === toolName);
  const name = tool?.title ?? toolName;
  const live = status.type === "running";
  const working = result === undefined && (live || approval?.approved === true);
  const took = useDuration(working && (!approval || approval.approved === true));
  const progress = useProgress(toolCallId);
  const asked = useQuestion(toolCallId);

  if (approval && approval.approved === undefined && result === undefined)
    return (
      <Prompt
        toolCallId={toolCallId}
        args={args}
        tool={tool}
        name={name}
        answer={(approved) => void respondToApproval({ approved })}
      />
    );
  const label =
    approval?.approved === false
      ? "denied"
      : isError
        ? "failed"
        : result === undefined
          ? live || approval?.approved
            ? "running"
            : "not finished"
          : "ran";
  const denied = approval?.approved === false;
  const { pictures, rest } = splitResult(result);
  const shown = result === undefined || denied ? [] : rest;
  return (
    <div className="my-1">
      <details className="group/tool font-mono text-[12px] [font-variant-ligatures:none]">
        <summary className="text-muted-foreground hover:text-foreground flex w-fit max-w-full cursor-pointer list-none items-baseline gap-2 transition-colors [&::-webkit-details-marker]:hidden">
          <span
            aria-hidden
            className={cn(
              "inline-block shrink-0 transition-transform group-open/tool:rotate-90",
              label === "running" ? "text-blue-500" : "text-muted-foreground/50",
            )}
          >
            {">"}
          </span>
          <span className={cn("min-w-0 truncate", label === "running" && "shimmer")}>
            {label} {name}
            {label === "running" && progress && `: ${progress}`}
          </span>
          {result !== undefined && !denied && took !== undefined && (
            <span className="shrink-0">in {took.toFixed(1)} s</span>
          )}
        </summary>
        <dl className="border-foreground/10 text-muted-foreground ms-[5px] mt-1 flex flex-col gap-1 border-s ps-4 wrap-break-word whitespace-pre-wrap">
          {[
            ...detailsOf(args),
            ...shown.map((item) => ({
              label: isError ? "problem" : "result",
              value: asText(item),
            })),
          ].map((detail, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: the list never changes its order.
            <div key={index} className="flex gap-2">
              <dt className="text-muted-foreground/60 shrink-0">{detail.label}</dt>
              <dd className="min-w-0">{detail.value}</dd>
            </div>
          ))}
        </dl>
      </details>
      {live && asked && <Question key={asked.id} question={asked} />}
      {pictures.map((picture) => (
        <img
          key={picture}
          src={picture}
          alt={`From ${name}`}
          className="rounded-thread mt-2 max-h-96 max-w-full"
        />
      ))}
    </div>
  );
}
