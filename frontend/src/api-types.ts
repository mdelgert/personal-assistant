// Made by `make api-types` from the backend. Don't edit it.

export type ChatMessages = {
  messages: Array<Record<string, unknown>>;
};

export type ChatSummary = {
  id: string;
  title: string;
  updated_at: string;
};

export type Health = {
  status: string;
  commit: string;
  version: string;
  environment: string;
};

export type SignIn = {
  password: string;
};
