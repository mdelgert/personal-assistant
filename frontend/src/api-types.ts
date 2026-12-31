// Made by `make api-types` from the backend. Don't edit it.

export type Action = "accept" | "decline" | "cancel";

export type Answer = {
  action: Action;
  content?: Record<string, unknown> | null;
};

export type Approval = {
  call_id: string;
  server: string;
  tool: string;
  fingerprint: string;
  offer_always: boolean;
  expires_at: number;
};

export type ChatChange = {
  title?: string | null;
  archived?: boolean | null;
  pinned?: boolean | null;
};

export type ChatMessages = {
  messages: Array<Record<string, unknown>>;
};

export type ChatSummary = {
  id: string;
  title: string;
  updated_at: string;
  archived?: boolean;
  pinned?: boolean;
  model?: string | null;
};

export type Choice = {
  server: string;
  name: string;
  setting: Setting;
  fingerprint: string;
  was: Setting;
};

export type ChosenModels = {
  models: Array<ModelName>;
};

export type DefaultModel = {
  model: ModelName;
};

export type Device = "cpu" | "gpu";

export type Feedback = {
  reply_id: string;
  rating: Rating;
};

export type Health = {
  status: string;
  commit: string;
  version: string;
  environment: string;
  sign_in: boolean;
};

export type Hints = {
  read_only?: boolean | null;
  destructive?: boolean | null;
  open_world?: boolean | null;
};

export type Instructions = {
  text: string;
};

export type Kind = "openai" | "anthropic" | "openrouter" | "ollama" | "compatible";

export type ListenerChoice = {
  id: string;
  name: string;
  gpu: boolean;
  download: number;
};

export type ListenerDownload = {
  listener: string;
  device: Device;
  percent: number;
  problem: string;
};

export type Listening = {
  listener: string;
  device: Device;
  listeners: Array<ListenerChoice>;
  gpu_problem: string;
  loaded: string;
  note: string;
  download: ListenerDownload | null;
};

export type ListeningChange = {
  listener?: string | null;
  device?: Device | null;
};

export type Lock = "ask" | "block";

export type ModelInfo = {
  name: string;
  context: number;
  images?: boolean;
  cloud?: boolean;
  default?: boolean;
};

export type ModelName = string;

export type NewProvider = {
  name: string;
  kind: Kind;
  url?: string;
  key?: string;
};

export type NewServer = {
  name: string;
  url: string;
  trusted?: boolean;
  token?: string;
};

export type ProviderChange = {
  enabled: boolean;
};

export type ProviderInfo = {
  name: string;
  kind: Kind;
  url: string;
  has_key: boolean;
  models: Array<string>;
  enabled: boolean;
};

export type Question = {
  id: string;
  call: string;
  server: string;
  message: string;
  form?: Record<string, unknown> | null;
  link?: string | null;
  open?: boolean;
};

export type Rating = "positive" | "negative";

export type ReadAloud = {
  voice?: string;
  second?: string;
  share?: number;
  speed?: number;
  noise_suppression?: boolean;
  echo_cancellation?: boolean;
  auto_gain?: boolean;
  sensitivity?: number;
  shortest?: number;
  pause?: number;
  text: string;
};

export type SavedInstructions = {
  text: string;
  default: string;
};

export type SavedStarters = {
  starters: Array<Starter>;
  default: Array<Starter>;
  most: number;
};

export type ServerInfo = {
  name: string;
  url: string | null;
  trusted: boolean;
  has_token: boolean;
  about: string;
  state: ServerState;
};

export type ServerState = "ready" | "failing" | "sign_in" | "off";

export type Setting = "always_allow" | "needs_approval" | "always_ask" | "blocked";

export type SignIn = {
  password: string;
};

export type SignInAddress = {
  url: string;
};

export type SignInAnswer = {
  url: string;
};

export type Starter = {
  label: string;
  prompt: string;
};

export type Starters = {
  starters: Array<Starter>;
};

export type Storage = {
  database: "SQLite" | "PostgreSQL";
};

export type Suggestions = {
  suggestions: Array<string>;
};

export type Switched = {
  on: boolean;
};

export type ToolInfo = {
  server: string;
  name: string;
  model_name: string;
  title: string;
  description: string;
  hints: Hints;
  read_only: boolean;
  setting: Setting;
  reviewed: boolean;
  lock: Lock | null;
  fingerprint: string;
};

export type Tuning = {
  voice?: string;
  second?: string;
  share?: number;
  speed?: number;
  noise_suppression?: boolean;
  echo_cancellation?: boolean;
  auto_gain?: boolean;
  sensitivity?: number;
  shortest?: number;
  pause?: number;
};

export type VoiceChoice = {
  id: string;
  name: string;
  kind: string;
};

export type VoiceState = {
  available: boolean;
  speaks: boolean;
  voices: Array<VoiceChoice>;
  defaults: Tuning;
  sample: string;
  listening: Listening;
};
