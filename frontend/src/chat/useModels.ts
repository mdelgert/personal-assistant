import { useAuiState } from "@assistant-ui/react";
import { useEffect, useState } from "react";
import { read } from "../api";
import type { ModelInfo } from "../api-types";

/** The models Ollama has. The server says how much context a model has only once it is loaded. */
export function useModels(): ModelInfo[] {
  const [models, setModels] = useState<ModelInfo[]>([]);
  const running = useAuiState((s) => s.thread.isRunning);
  useEffect(() => {
    if (running) return;
    // Without the list, sending a message says what is wrong.
    read<ModelInfo[]>("models").then(setModels, () => {});
  }, [running]);
  return models;
}
