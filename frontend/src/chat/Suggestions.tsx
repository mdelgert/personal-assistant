"use client";

import { AuiIf, ThreadPrimitive, useAuiState } from "@assistant-ui/react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

const SUGGESTIONS = [
  {
    label: "Plan a road trip",
    prompt:
      "Plan a four-day road trip from San Francisco to Los Angeles along the coast. Tell me where to stay each night, how long each day's drive is, and one thing worth stopping for each day.",
  },
  {
    label: "Plan a dinner party",
    prompt:
      "I'm hosting a Sunday lamb roast for six people. Plan the menu, a cooking timeline and a shopping list.",
  },
  {
    label: "Explain Monty Hall",
    prompt: "I don't get the Monty Hall problem. Explain why switching doors is better.",
  },
  { label: "Compare in a table", prompt: "Compare tea and coffee in a table." },
  {
    label: "Write some code",
    prompt: "Write a short Python function that says if a word is a palindrome.",
  },
];

const suggestionChipClass =
  "border-foreground/10 bg-background text-muted-foreground hover:border-foreground/25 hover:text-foreground rounded-control h-8 border px-3 text-[13px] transition-colors";

export function Suggestions(): ReactNode {
  const isComposerEmpty = useAuiState((s) => s.composer.isEmpty);

  return (
    // Typing hides the suggestions without unmounting them: the empty view is
    // centred, so collapsing a block this tall moves the composer out from
    // under the cursor. inert keeps the hidden chips out of the tab order.
    <div
      inert={!isComposerEmpty}
      className={cn(
        "animate-in fade-in mx-auto flex max-w-[34rem] flex-wrap items-center justify-center gap-2 transition-opacity duration-200 motion-reduce:animate-none",
        !isComposerEmpty && "opacity-0",
      )}
    >
      {SUGGESTIONS.map((suggestion) => (
        <ThreadPrimitive.Suggestion
          key={suggestion.prompt}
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
