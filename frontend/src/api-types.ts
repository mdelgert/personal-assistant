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

export type Lock = "ask" | "block";

export type ModelInfo = {
  name: string;
  context: number;
  images?: boolean;
  cloud?: boolean;
};

export type NewServer = {
  name: string;
  url: string;
  trusted?: boolean;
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

export type ServerInfo = {
  name: string;
  url: string | null;
  trusted: boolean;
  state: ServerState;
};

export type ServerState = "ready" | "failing" | "sign_in";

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

export type Suggestions = {
  suggestions: Array<string>;
};

export type ToolChoice = {
  server: string;
  name: string;
  setting: Setting;
  fingerprint: string;
  was: Setting;
};

export type ToolInfo = {
  server: string;
  name: string;
  model_name: string;
  title: string;
  description: string;
  hints: Hints;
  setting: Setting;
  reviewed: boolean;
  lock: Lock | null;
  fingerprint: string;
};

export type VoiceChoice = {
  id: string;
  name: string;
  kind: string;
};

export type VoiceState = {
  available: boolean;
  voices: Array<VoiceChoice>;
  default: string;
};
