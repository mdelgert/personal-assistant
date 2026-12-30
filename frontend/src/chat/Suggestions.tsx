"use client";

import { AuiIf, ThreadPrimitive, useAuiState } from "@assistant-ui/react";
import { type ReactNode, useEffect, useState } from "react";
import { cn } from "@/lib/utils";
import { read } from "../api";
import type { SavedStarters, Starter } from "../api-types";

export const STARTERS_CHANGED = "starters-changed";

/** Undefined until the server has answered. */
function useStarters() {
  const [starters, setStarters] = useState<Starter[]>();
  useEffect(() => {
    const load = () =>
      void read<SavedStarters>("starters").then(
        ({ starters }) => setStarters(starters),
        () => {},
      );
    load();
    window.addEventListener(STARTERS_CHANGED, load);
    return () => window.removeEventListener(STARTERS_CHANGED, load);
  }, []);
  return starters;
}

const suggestionChipClass =
  "border-foreground/10 bg-background text-muted-foreground hover:border-foreground/25 hover:text-foreground rounded-control h-8 border px-3 text-[13px] transition-colors";

export function Suggestions(): ReactNode {
  const isComposerEmpty = useAuiState((s) => s.composer.isEmpty);
  const starters = useStarters();

  return (
    // Typing hides the suggestions without unmounting them: the empty view is
    // centred, so collapsing a block this tall moves the composer out from
    // under the cursor. inert keeps the hidden chips out of the tab order.
    // For the same reason there is room for two rows until they are known.
    <div
      inert={!isComposerEmpty}
      className={cn(
        "animate-in fade-in mx-auto flex max-w-[34rem] flex-wrap items-center justify-center gap-2 transition-opacity duration-200 motion-reduce:animate-none",
        !starters && "min-h-18",
        !isComposerEmpty && "opacity-0",
      )}
    >
      {starters?.map((suggestion, index) => (
        <ThreadPrimitive.Suggestion
          // biome-ignore lint/suspicious/noArrayIndexKey: two can be the same, and they hold nothing.
          key={index}
          prompt={suggestion.prompt}
          send
          className={suggestionChipClass}
        >
          {suggestion.label}
        </ThreadPrimitive.Suggestion>
      ))}
    </div>
  );
}

export function FollowUps(): ReactNode {
  const suggestions = useAuiState((s) => s.thread.suggestions);

  return (
    <AuiIf
      condition={(s) => !s.thread.isEmpty && !s.thread.isRunning && s.thread.suggestions.length > 0}
    >
      <div className="animate-in fade-in flex [scrollbar-width:none] gap-2 overflow-x-auto duration-200 motion-reduce:animate-none [&::-webkit-scrollbar]:hidden">
        {suggestions.map((suggestion) => (
          <ThreadPrimitive.Suggestion
            key={suggestion.prompt}
            prompt={suggestion.prompt}
            send
            className={cn(suggestionChipClass, "shrink-0 whitespace-nowrap")}
          >
            {suggestion.prompt}
          </ThreadPrimitive.Suggestion>
        ))}
      </div>
    </AuiIf>
  );
}
