import { Menu } from "@base-ui/react/menu";
import { ChevronUpIcon, InfoIcon, LogOutIcon, SettingsIcon, WrenchIcon } from "lucide-react";
import { useState } from "react";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { About } from "../About";
import { InstructionSettings } from "./InstructionSettings";
import { ModelSettings } from "./ModelSettings";
import { menuContentClass, menuItemClass } from "./styles";
import { ToolSettings } from "./ToolSettings";
import { VoiceSettings } from "./VoiceSettings";

export function Account({ onSignOut }: { onSignOut: (() => void) | undefined }) {
  const [about, setAbout] = useState(false);
  const [tools, setTools] = useState(false);
  const [settings, setSettings] = useState(false);
  return (
    <div className="border-foreground/10 -mx-3 mt-3 -mb-3 shrink-0 border-t p-3">
      <Menu.Root>
        <Menu.Trigger
          aria-label="Account"
          className="text-muted-foreground hover:text-foreground hover:bg-foreground/[0.04] rounded-control flex h-8 w-full items-center gap-2 px-2 text-[13px] transition-colors"
        >
          <span
            aria-hidden
            className="bg-foreground/[0.08] grid size-5 shrink-0 place-items-center rounded-sm font-mono text-[10px]"
          >
            O
          </span>
          <span className="text-foreground min-w-0 flex-1 truncate text-left">Owner</span>
          <ChevronUpIcon className="size-3 shrink-0" />
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Positioner
            className="isolate z-50 outline-none"
            side="top"
            align="start"
            sideOffset={6}
          >
            <Menu.Popup className={cn(menuContentClass, "min-w-44")}>
              <Menu.Item className={menuItemClass} onClick={() => setSettings(true)}>
                <SettingsIcon className="size-3.5" />
                Settings
              </Menu.Item>
              <Menu.Item className={menuItemClass} onClick={() => setTools(true)}>
                <WrenchIcon className="size-3.5" />
                Tools
              </Menu.Item>
              <Menu.Item className={menuItemClass} onClick={() => setAbout(true)}>
                <InfoIcon className="size-3.5" />
                About
              </Menu.Item>
              {onSignOut && (
                <Menu.Item className={menuItemClass} onClick={onSignOut}>
                  <LogOutIcon className="size-3.5" />
                  Sign out
                </Menu.Item>
              )}
            </Menu.Popup>
          </Menu.Positioner>
        </Menu.Portal>
      </Menu.Root>
      <Dialog open={settings} onOpenChange={setSettings}>
        <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-xl">
          <DialogTitle>Settings</DialogTitle>
          <ModelSettings />
          <InstructionSettings />
          <VoiceSettings />
        </DialogContent>
      </Dialog>
      <Dialog open={tools} onOpenChange={setTools}>
        <DialogContent className="sm:max-w-xl">
          <DialogTitle>Tools</DialogTitle>
          <ToolSettings />
        </DialogContent>
      </Dialog>
      <Dialog open={about} onOpenChange={setAbout}>
        <DialogContent>
          <DialogTitle>About</DialogTitle>
          <About />
        </DialogContent>
      </Dialog>
    </div>
  );
}
