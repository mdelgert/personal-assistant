import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { InstructionSettings } from "./InstructionSettings";
import { ModelSettings } from "./ModelSettings";
import { VoiceSettings } from "./VoiceSettings";

export function SettingsDialog(props: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog {...props}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-xl">
        <DialogTitle>Settings</DialogTitle>
        <ModelSettings />
        <InstructionSettings />
        <VoiceSettings />
      </DialogContent>
    </Dialog>
  );
}
