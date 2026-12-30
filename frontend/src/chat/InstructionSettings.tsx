import { type FormEvent, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api, read } from "../api";
import type { Instructions } from "../api-types";

export function InstructionSettings() {
  const [saved, setSaved] = useState<string>();
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    read<Instructions>("instructions").then(
      ({ text }) => {
        setSaved(text);
        setText(text);
      },
      (reason: Error) => setError(reason.message),
    );
  }, []);
  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await api("instructions", { text }, "PUT");
      setSaved(text);
    } catch (reason) {
      setError((reason as Error).message);
    }
  };
  return (
    <form aria-label="Instructions" onSubmit={save} className="flex flex-col gap-2">
      <h3 className="text-[13px] font-medium">Instructions</h3>
      <Textarea
        aria-label="Instructions"
        placeholder="For example: Use metric units. Keep answers short."
        maxLength={6000}
        disabled={saved === undefined}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="max-h-60"
      />
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
      <div className="flex items-center gap-2">
        <p className="text-muted-foreground flex-1 text-xs">
          The assistant gets these with every message, in every chat. They can't change what its
          tools may do.
        </p>
        <Button type="submit" variant="outline" disabled={saved === undefined || text === saved}>
          {saved === text && saved ? "Saved" : "Save"}
        </Button>
      </div>
    </form>
  );
}
