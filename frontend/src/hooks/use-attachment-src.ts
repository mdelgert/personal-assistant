import { useAuiState } from "@assistant-ui/react";
import { useEffect, useState } from "react";

/** The address of an attached picture: a file that was just picked, or one from a saved message. */
export function useAttachmentSrc() {
  const file = useAuiState((s) => (s.attachment.type === "image" ? s.attachment.file : undefined));
  const saved = useAuiState((s) =>
    s.attachment.content?.map((part) => (part.type === "image" ? part.image : "")).find(Boolean),
  );
  const [opened, setOpened] = useState<{ file: File; url: string }>();
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setOpened({ file, url });
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return file ? (opened?.file === file ? opened.url : undefined) : saved;
}
