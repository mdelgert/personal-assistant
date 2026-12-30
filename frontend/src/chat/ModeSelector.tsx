import { Menu } from "@base-ui/react/menu";
import { CheckIcon, ChevronDownIcon, ShieldCheckIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { menuContentClass, menuItemClass } from "./styles";

/** Only Manual exists for now. The server has no way to choose Auto, whatever the page sends. */
export function ModeSelector() {
  return (
    <Menu.Root>
      <Menu.Trigger
        aria-label="Mode: Manual"
        className="text-muted-foreground hover:text-foreground rounded-control flex h-7 shrink-0 items-center gap-1.5 px-2 text-[13px] transition-colors"
      >
        <ShieldCheckIcon className="size-3.5" />
        <span className="hidden sm:inline">Manual</span>
        <ChevronDownIcon className="hidden size-3.5 sm:block" />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner className="isolate z-50 outline-none" side="top" sideOffset={6}>
          <Menu.Popup className={cn(menuContentClass, "max-w-72")}>
            <Menu.RadioGroup value="manual">
              <Menu.RadioItem value="manual" className={cn(menuItemClass, "items-start")}>
                <CheckIcon className="mt-0.5 size-3.5 shrink-0" />
                <span>
                  Manual
                  <span className="text-muted-foreground block text-xs">
                    Tools that need approval ask first.
                  </span>
                </span>
              </Menu.RadioItem>
              <Menu.RadioItem
                value="auto"
                disabled
                className={cn(menuItemClass, "cursor-default items-start opacity-60")}
              >
                <span className="size-3.5 shrink-0" />
                <span>
                  Auto (not available)
                  <span className="text-muted-foreground block text-xs">
                    Its safety check has to pass its tests first.
                  </span>
                </span>
              </Menu.RadioItem>
            </Menu.RadioGroup>
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}
