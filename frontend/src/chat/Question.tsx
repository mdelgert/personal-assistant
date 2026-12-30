import { PlugIcon } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import {
  field,
  ghostButton,
  inkButton,
  mono,
  paper,
} from "@/components/assistant-ui/elements/surfaces";
import { cn } from "@/lib/utils";
import { api } from "../api";
import type { Question as Asked } from "../api-types";

type Choice = { value: string; label: string };

/** The parts of JSON schema that MCP allows in a question. */
type Field = {
  type?: string;
  title?: string;
  description?: string;
  default?: unknown;
  format?: string;
  enum?: string[];
  enumNames?: string[];
  oneOf?: { const: string; title?: string }[];
  anyOf?: { const: string; title?: string }[];
  items?: Field;
  minimum?: number;
  maximum?: number;
  minLength?: number;
  maxLength?: number;
  pattern?: string;
};

const INPUTS: Record<string, string> = { email: "email", uri: "url", date: "date" };

function choicesOf(asked: Field): Choice[] {
  const named = asked.oneOf ?? asked.anyOf;
  if (named) return named.map((each) => ({ value: each.const, label: each.title ?? each.const }));
  return (asked.enum ?? []).map((value, index) => ({
    value,
    label: asked.enumNames?.[index] ?? value,
  }));
}

/** The answer as the server wants it. Fields that were left empty are left out. */
export function answerFrom(fields: Record<string, Field>, form: FormData) {
  const answer: Record<string, unknown> = {};
  for (const [name, { type }] of Object.entries(fields)) {
    const text = String(form.get(name) ?? "");
    if (type === "boolean") answer[name] = form.has(name);
    else if (type === "array") answer[name] = form.getAll(name);
    else if (text === "") continue;
    else answer[name] = type === "number" || type === "integer" ? Number(text) : text;
  }
  return answer;
}

const inputClass = cn(
  field,
  "text-foreground/80 focus-visible:ring-foreground/20 rounded-lg px-2.5 py-1.5 text-xs outline-none focus-visible:ring-1",
);

function Input({ name, asked, required }: { name: string; asked: Field; required: boolean }) {
  const id = useId();
  const label = asked.title ?? name;
  const start = asked.default;
  const title = (
    <>
      {label}
      {required && <span aria-hidden> *</span>}
    </>
  );
  const help = asked.description && (
    <span id={`${id}-help`} className="text-muted-foreground text-xs">
      {asked.description}
    </span>
  );
  const about = asked.description ? { "aria-describedby": `${id}-help` } : {};

  if (asked.type === "boolean")
    return (
      <div className="flex flex-col gap-1">
        <label className="flex items-center gap-2 text-xs">
          <input type="checkbox" name={name} defaultChecked={start === true} {...about} />
          {label}
        </label>
        {help}
      </div>
    );
  if (asked.type === "array")
    return (
      <fieldset className="flex flex-col gap-1" {...about}>
        <legend className={cn(mono, "text-muted-foreground mb-1")}>{title}</legend>
        {choicesOf(asked.items ?? {}).map((choice) => (
          <label key={choice.value} className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              name={name}
              value={choice.value}
              defaultChecked={Array.isArray(start) && start.includes(choice.value)}
            />
            {choice.label}
          </label>
        ))}
        {help}
      </fieldset>
    );
  const choices = choicesOf(asked);
  const number = asked.type === "number" || asked.type === "integer";
  const common = { id, name, required, className: inputClass, ...about };
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className={cn(mono, "text-muted-foreground")}>
        {title}
      </label>
      {choices.length > 0 ? (
        <select {...common} defaultValue={typeof start === "string" ? start : ""}>
          <option value="">Choose</option>
          {choices.map((choice) => (
            <option key={choice.value} value={choice.value}>
              {choice.label}
            </option>
          ))}
        </select>
      ) : (
        <input
          {...common}
          type={number ? "number" : (INPUTS[asked.format ?? ""] ?? "text")}
          defaultValue={start === undefined || start === null ? "" : String(start)}
          step={asked.type === "integer" ? 1 : "any"}
          min={asked.minimum}
          max={asked.maximum}
          minLength={asked.minLength}
          maxLength={asked.maxLength}
          autoComplete="off"
        />
      )}
      {help}
    </div>
  );
}

/** A question from an MCP server. The answer goes to that server only, and allows nothing. */
export function Question({ question }: { question: Asked }) {
  const { id, server, message, form, link } = question;
  const titleId = useId();
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const fields = (form?.properties ?? {}) as Record<string, Field>;
  const required = (form?.required ?? []) as string[];

  const send = async (action: "accept" | "decline" | "cancel", content?: object) => {
    setSending(true);
    setError("");
    try {
      await api(`questions/${id}`, { action, content });
    } catch (reason) {
      setError((reason as Error).message);
      setSending(false);
    }
  };
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void send("accept", form ? answerFrom(fields, new FormData(event.currentTarget)) : undefined);
  };

  return (
    <form
      aria-labelledby={titleId}
      onSubmit={submit}
      className={cn(paper, "my-2 flex w-full max-w-sm flex-col gap-3.5 rounded-[20px] p-4")}
    >
      <div className="flex items-center gap-2.5">
        <span className="bg-foreground/[0.05] text-muted-foreground flex size-7 shrink-0 items-center justify-center rounded-lg">
          <PlugIcon className="size-3.5" />
        </span>
        <p id={titleId} className="min-w-0 flex-1 truncate text-[13.5px] font-medium">
          {server} has a question
        </p>
      </div>
      <p className="text-muted-foreground text-xs leading-relaxed wrap-break-word whitespace-pre-wrap">
        {message}
      </p>
      {link && (
        <p className="flex flex-col gap-1 text-xs">
          <a
            href={link}
            target="_blank"
            rel="noopener noreferrer"
            className="break-all underline underline-offset-2"
          >
            {link}
          </a>
          <span className="text-muted-foreground">
            Opens in a new tab. Check the address first, and press Answer when you are done there.
          </span>
        </p>
      )}
      {Object.entries(fields).map(([name, asked]) => (
        <Input key={name} name={name} asked={asked} required={required.includes(name)} />
      ))}
      {error && (
        <p role="alert" className="text-destructive text-xs">
          {error}
        </p>
      )}
      <div className="flex min-h-8 flex-wrap items-center justify-end gap-2">
        <button
          type="button"
          disabled={sending}
          onClick={() => send("cancel")}
          className={cn(ghostButton, "h-8 px-3.5 text-xs font-medium")}
        >
          Cancel
        </button>
        <button
          type="button"
          disabled={sending}
          onClick={() => send("decline")}
          className={cn(ghostButton, "h-8 px-3.5 text-xs font-medium")}
        >
          Decline
        </button>
        <button
          type="submit"
          disabled={sending}
          className={cn(
            inkButton,
            "flex h-8 items-center rounded-full px-3.5 text-xs font-medium disabled:opacity-40",
          )}
        >
          Answer
        </button>
      </div>
    </form>
  );
}
