import { useState } from "react";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { About } from "../About";
import { InstructionSettings } from "./InstructionSettings";
import { ModelSettings } from "./ModelSettings";
import { StarterSettings } from "./StarterSettings";
import { ToolSettings } from "./ToolSettings";
import { VoiceSettings } from "./VoiceSettings";

const SECTIONS = [
  ["Models", ModelSettings],
  ["Instructions", InstructionSettings],
  ["Starters", StarterSettings],
  ["Voice", VoiceSettings],
  ["MCP connectors", ToolSettings],
  ["About", About],
] as const;

type Name = (typeof SECTIONS)[number][0];

export function SettingsDialog(props: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const [section, setSection] = useState<Name>("Models");
  return (
    <Dialog {...props}>
      <DialogContent
        data-settings
        className="phone:top-0 phone:left-0 phone:h-dvh phone:max-w-none phone:translate-none phone:rounded-none phone:p-4 flex h-[min(85dvh,44rem)] flex-col sm:max-w-2xl"
      >
        <DialogTitle>Settings</DialogTitle>
        <Tabs value={section} onValueChange={setSection} className="min-h-0 flex-1 gap-4">
          <TabsList className="phone:hidden">
            {SECTIONS.map(([name]) => (
              <TabsTrigger key={name} value={name}>
                {name}
              </TabsTrigger>
            ))}
          </TabsList>
          {/* The row of tabs doesn't fit there. */}
          <Select value={section} onValueChange={(name) => name && setSection(name)}>
            <SelectTrigger aria-label="Section" className="phone:flex hidden w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent alignItemWithTrigger={false}>
              {SECTIONS.map(([name]) => (
                <SelectItem key={name} value={name}>
                  {name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {SECTIONS.map(([name, Section]) => (
            // Kept, so what is half typed survives a look at another section.
            <TabsContent
              key={name}
              value={name}
              keepMounted
              className="min-h-0 overflow-y-auto p-1 data-ending-style:hidden"
            >
              <Section />
            </TabsContent>
          ))}
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
