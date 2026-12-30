// Made by `make api-types` from the backend. Don't edit it.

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
};

export type ModelInfo = {
  name: string;
  context: number;
};

export type Rating = "positive" | "negative";

export type SignIn = {
  password: string;
};

export type Suggestions = {
  suggestions: Array<string>;
};
