import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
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

export function SettingsDialog(props: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog {...props}>
      <DialogContent className="flex h-[min(85dvh,44rem)] flex-col sm:max-w-2xl">
        <DialogTitle>Settings</DialogTitle>
        <Tabs defaultValue="Models" className="min-h-0 flex-1 gap-4">
          <div className="overflow-x-auto">
            <TabsList>
              {SECTIONS.map(([name]) => (
                <TabsTrigger key={name} value={name}>
                  {name}
                </TabsTrigger>
              ))}
            </TabsList>
          </div>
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
