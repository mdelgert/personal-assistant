import {
  AuiIf,
  ComposerPrimitive,
  MessagePrimitive,
  useAuiEvent,
  useAuiState,
} from "@assistant-ui/react";
import { ArrowUpIcon, CloudIcon, PlusIcon, SettingsIcon, SquareIcon } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { ComposerAttachments } from "@/components/assistant-ui/elements/attachment.aui";
import { ContextDisplay } from "@/components/assistant-ui/elements/context-display.aui";
import { ModelSelector } from "@/components/assistant-ui/elements/model-selector.aui";
import { TooltipIconButton } from "@/components/assistant-ui/elements/tooltip-icon-button";
import { setSeesImages } from "./attachments";
import { ModeSelector } from "./ModeSelector";
import { SettingsDialog } from "./SettingsDialog";
import { useModels } from "./useModels";
import { VoiceBar, VoiceButton } from "./Voice";

const iconButtonClass =
  "text-muted-foreground hover:text-foreground rounded-control grid size-7 shrink-0 place-items-center transition-colors disabled:opacity-40";

/**
 * The model picked here, else the one this chat used last, else the default for new chats. If that
 * one is gone, a model on this computer: a chat never moves to the cloud by itself.
 */
function useModel() {
  const models = useModels();
  const chat = useAuiState((s) => s.threadListItem.id);
  const saved = useAuiState((s) => s.threadListItem.custom?.model);
  const [picked, setPicked] = useState<Record<string, string>>({});
  const wanted = picked[chat] ?? saved;
  const model =
    models.find((each) => (wanted ? each.name === wanted : each.default)) ??
    models.find((each) => !each.cloud);
  const pick = (name: string) => setPicked((before) => ({ ...before, [chat]: name }));
  return { models, model, pick };
}

/** Why a file can't be sent. One that isn't accepted at all has no tile to say it. */
function AttachmentProblem() {
  const failed = useAuiState((s) => {
    const status = s.composer.attachments.find((each) => each.status.type === "incomplete")?.status;
    return status?.type === "incomplete" ? status.message : undefined;
  });
  const [refused, setRefused] = useState("");
  useAuiEvent("composer.attachmentAddError", ({ reason, contentType }) => {
    if (reason !== "not-accepted") return setRefused("");
    const image = contentType?.startsWith("image/");
    setRefused(
      image ? "This model can't see images" : "Only images and text files can be attached",
    );
  });
  useAuiEvent("composer.attachmentAdd", () => setRefused(""));
  useAuiEvent("composer.send", () => setRefused(""));
  const problem = failed || refused;
  if (!problem) return null;
  return (
    <p role="alert" className="text-destructive px-4 pt-2 text-sm">
      {problem}
    </p>
  );
}

export function Composer() {
  const { models, model, pick } = useModel();
  const [settings, setSettings] = useState(false);
  const seesImages = model?.images ?? false;
  useEffect(() => setSeesImages(seesImages), [seesImages]);
  const options = useMemo(
    () =>
      models.map(({ name, cloud }) => ({
        id: name,
        name,
        ...(cloud && { description: "Chats with it leave this computer" }),
      })),
    [models],
  );

  return (
    <>
      <ComposerPrimitive.Root className="relative w-full">
        <ComposerPrimitive.AttachmentDropzone className="border-foreground/10 bg-muted/30 focus-within:border-foreground/25 data-[dragging=true]:border-foreground/25 rounded-thread flex flex-col border transition-colors">
          <VoiceBar />
          <div className="px-3 pt-3 has-[>:empty]:hidden">
            <ComposerAttachments />
          </div>
          <AttachmentProblem />
          <ComposerPrimitive.Input asChild autoFocus>
            <textarea
              data-composer-input
              aria-label="Message"
              placeholder="Send a message..."
              rows={1}
              className="placeholder:text-muted-foreground field-sizing-content max-h-48 w-full resize-none bg-transparent px-4 pt-3 pb-2 text-base leading-6 focus:outline-none"
            />
          </ComposerPrimitive.Input>
          <div className="flex items-center justify-between gap-2 px-2 pb-2">
            <div className="flex min-w-0 items-center gap-1">
              <ComposerPrimitive.AddAttachment asChild>
                <button
                  type="button"
                  aria-label="Add files"
                  title={model?.images ? "Add images or text files" : "Add text files"}
                  className={iconButtonClass}
                >
                  <PlusIcon className="size-4" />
                </button>
              </ComposerPrimitive.AddAttachment>
              <ModelSelector
                models={options}
                value={model?.name}
                onValueChange={pick}
                variant="ghost"
                size="sm"
                className="text-muted-foreground hover:text-foreground rounded-control h-7 min-w-0 text-[13px] font-normal"
              />
              <ModeSelector />
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {model && model.context > 0 && (
                <>
                  <ContextDisplay.Text
                    modelContextWindow={model.context}
                    side="top"
                    className="text-muted-foreground hover:text-foreground rounded-control h-7 px-2 text-[12px] hover:bg-transparent max-sm:hidden"
                  />
                  {/* The numbers leave no room for the model's name on a phone. They are in its tooltip. */}
                  <ContextDisplay.Ring
                    modelContextWindow={model.context}
                    side="top"
                    className="text-muted-foreground hover:text-foreground rounded-control size-7 p-1 hover:bg-transparent sm:hidden"
                  />
                </>
              )}
              <TooltipIconButton
                tooltip="Settings"
                onClick={() => setSettings(true)}
                className="text-muted-foreground hover:text-foreground size-7"
              >
                <SettingsIcon />
              </TooltipIconButton>
              <VoiceButton />
              <AuiIf condition={(s) => !s.thread.isRunning}>
                <ComposerPrimitive.Send asChild>
                  <button
                    type="button"
                    aria-label="Send message"
                    className="bg-primary text-primary-foreground rounded-control grid size-7 place-items-center transition-opacity disabled:opacity-40"
                  >
                    <ArrowUpIcon className="size-4" />
                  </button>
                </ComposerPrimitive.Send>
              </AuiIf>
              <AuiIf condition={(s) => s.thread.isRunning}>
                <ComposerPrimitive.Cancel asChild>
                  <button
                    type="button"
                    aria-label="Stop generating"
                    className="bg-primary text-primary-foreground rounded-control grid size-7 place-items-center"
                  >
                    <SquareIcon className="size-3 fill-current" />
                  </button>
                </ComposerPrimitive.Cancel>
              </AuiIf>
            </div>
          </div>
        </ComposerPrimitive.AttachmentDropzone>
        {model?.cloud && (
          <p className="text-muted-foreground mt-2 flex items-center justify-center gap-1.5 text-xs">
            <CloudIcon className="size-3.5" />
            This model is not on this computer. What you send goes to {model.name.split("/")[0]}.
          </p>
        )}
      </ComposerPrimitive.Root>
      {/* Outside the form, whose handlers would also get the dialog's keys and submits. */}
      <SettingsDialog open={settings} onOpenChange={setSettings} />
    </>
  );
}

export function EditComposer() {
  return (
    <MessagePrimitive.Root
      data-role="user"
      className="mx-auto flex w-full max-w-(--thread-max-width) flex-col items-end"
    >
      <ComposerPrimitive.Root className="border-foreground/10 bg-muted/30 focus-within:border-foreground/25 rounded-thread flex w-full max-w-[85%] flex-col border transition-colors">
        <div className="px-3 pt-3 has-[>:empty]:hidden">
          <ComposerAttachments />
        </div>
        <ComposerPrimitive.Input asChild autoFocus addAttachmentOnPaste={false}>
          <textarea
            aria-label="Edit message"
            rows={1}
            className="field-sizing-content max-h-48 min-h-12 w-full resize-none bg-transparent px-4 pt-3.5 pb-1 text-[15px] leading-6 focus:outline-none"
          />
        </ComposerPrimitive.Input>
        <div className="flex items-center justify-end gap-1.5 px-2.5 pb-2.5">
          <ComposerPrimitive.Cancel asChild>
            <button
              type="button"
              className="text-muted-foreground hover:text-foreground rounded-control h-8 px-3 text-[13px] transition-colors"
            >
              Cancel
            </button>
          </ComposerPrimitive.Cancel>
          <ComposerPrimitive.Send asChild>
            <button
              type="button"
              className="bg-primary text-primary-foreground rounded-control h-8 px-3 text-[13px] font-medium transition-opacity disabled:opacity-40"
            >
              Update
            </button>
          </ComposerPrimitive.Send>
        </div>
      </ComposerPrimitive.Root>
    </MessagePrimitive.Root>
  );
}
