import {
  AudioLinesIcon,
  BoxIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  InfoIcon,
  PlugIcon,
  ScrollTextIcon,
  SparklesIcon,
} from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { AboutForOwner } from "../About";
import { InstructionSettings } from "./InstructionSettings";
import { ModelSettings } from "./ModelSettings";
import { StarterSettings } from "./StarterSettings";
import { ToolSettings } from "./ToolSettings";
import { VoiceSettings } from "./VoiceSettings";

const SECTIONS = [
  ["Models", BoxIcon, ModelSettings],
  ["Instructions", ScrollTextIcon, InstructionSettings],
  ["Starters", SparklesIcon, StarterSettings],
  ["Voice", AudioLinesIcon, VoiceSettings],
  ["MCP connectors", PlugIcon, ToolSettings],
  ["About", InfoIcon, AboutForOwner],
] as const;

type Name = (typeof SECTIONS)[number][0];

export function SettingsDialog(props: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog {...props}>
      <DialogContent
        data-settings
        className="phone:top-0 phone:left-0 phone:h-dvh phone:max-w-none phone:translate-none phone:rounded-none flex h-[min(85dvh,44rem)] gap-0 overflow-hidden p-0 sm:max-w-4xl"
      >
        <Sections />
      </DialogContent>
    </Dialog>
  );
}

/** A list beside the section. A narrow screen shows one or the other. */
function Sections() {
  const [section, setSection] = useState<Name>("Models");
  const [inside, setInside] = useState(false);
  return (
    <Tabs
      orientation="vertical"
      value={section}
      onValueChange={setSection}
      className="min-h-0 min-w-0 flex-1 gap-0"
    >
      <div
        className={cn(
          "border-foreground/10 sm:bg-foreground/[0.04] flex w-52 shrink-0 flex-col gap-3 p-3 max-sm:w-full max-sm:p-4 sm:border-r",
          inside && "max-sm:hidden",
        )}
      >
        <DialogTitle className="flex h-7 items-center px-2 max-sm:px-0">Settings</DialogTitle>
        <TabsList className="border-foreground/10 max-sm:divide-foreground/10 w-full gap-0.5 bg-transparent p-0 max-sm:gap-0 max-sm:divide-y max-sm:overflow-hidden max-sm:border">
          {SECTIONS.map(([name, Icon]) => (
            <TabsTrigger
              key={name}
              value={name}
              onClick={() => setInside(true)}
              className="rounded-control dark:data-active:bg-foreground/[0.08] hover:bg-foreground/[0.04] h-8 gap-2.5 border-0 px-2 text-[13px] max-sm:h-13 max-sm:rounded-none max-sm:px-4 max-sm:text-[15px] max-sm:bg-transparent! max-sm:text-foreground!"
            >
              <Icon className="text-muted-foreground" />
              {name}
              <ChevronRightIcon className="text-muted-foreground ml-auto sm:hidden" />
            </TabsTrigger>
          ))}
        </TabsList>
      </div>
      <div className={cn("flex min-w-0 flex-1 flex-col", !inside && "max-sm:hidden")}>
        <div className="border-foreground/10 flex h-13 shrink-0 items-center gap-1 border-b px-5 max-sm:px-1">
          <Button
            variant="ghost"
            size="icon"
            aria-label="All settings"
            className="sm:hidden"
            onClick={() => setInside(false)}
          >
            <ChevronLeftIcon />
          </Button>
          <h2 className="text-sm font-medium max-sm:text-base">{section}</h2>
        </div>
        {SECTIONS.map(([name, , Section]) => (
          // Kept, so what is half typed survives a look at another section.
          <TabsContent
            key={name}
            value={name}
            keepMounted
            className="min-h-0 overflow-y-auto p-5 data-ending-style:hidden max-sm:p-4"
          >
            <Section />
          </TabsContent>
        ))}
      </div>
    </Tabs>
  );
}
