import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api, read } from "../api";
import type { SavedInstructions } from "../api-types";

export function InstructionSettings() {
  const [saved, setSaved] = useState<SavedInstructions>();
  const [text, setText] = useState("");
  const [asking, setAsking] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const show = useCallback((now: SavedInstructions) => {
    setSaved(now);
    setText(now.text);
  }, []);
  useEffect(() => {
    read<SavedInstructions>("instructions").then(show, (reason: Error) => setError(reason.message));
  }, [show]);
  /** Saving nothing gives the default. */
  const save = async (text: string) => {
    setError("");
    try {
      show(await (await api("instructions", { text }, "PUT")).json());
      setDone(true);
    } catch (reason) {
      setError((reason as Error).message);
    }
  };
  const unchanged = text === saved?.text;
  return (
    <form
      aria-label="Instructions"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        void save(text);
      }}
      className="flex flex-col gap-2"
    >
      <Textarea
        aria-label="Instructions"
        maxLength={6000}
        disabled={!saved}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="max-h-60"
      />
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
      <p className="text-muted-foreground text-xs">
        This is all the assistant is told in every chat. Voice chats add how to speak. It can't
        change what tools may do.
      </p>
      <div className="flex justify-end gap-2">
        <Button
          type="button"
          variant="ghost"
          disabled={!saved || text === saved.default}
          onClick={() => setAsking(true)}
        >
          Restore default
        </Button>
        <Button type="submit" variant="outline" disabled={!saved || unchanged}>
          {done && unchanged ? "Saved" : "Save"}
        </Button>
      </div>
      <AlertDialog open={asking} onOpenChange={setAsking}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Restore the default instructions?</AlertDialogTitle>
            <AlertDialogDescription>
              Your own text is deleted. This can't be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => {
                setAsking(false);
                void save("");
              }}
            >
              Restore
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </form>
  );
}
