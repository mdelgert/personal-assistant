-- A made-up copy of the app's own tables, for the demo kit's two database servers. It runs in both PostgreSQL and
-- SQLite. The secrets in it are made up too: they are here so that you can see that nobody gets at them.
CREATE TABLE sessions (token_hash text PRIMARY KEY, credential text NOT NULL, expires_at double precision NOT NULL);
CREATE TABLE feedback (
  chat_id text, reply_id text, rating text NOT NULL, created_at double precision NOT NULL, PRIMARY KEY (chat_id, reply_id));
CREATE TABLE tools (
  server text, name text, fingerprint text NOT NULL, definition text NOT NULL, setting text NOT NULL,
  reviewed boolean NOT NULL, PRIMARY KEY (server, name));
CREATE TABLE servers (
  name text PRIMARY KEY, url text NOT NULL, trusted boolean NOT NULL, token text NOT NULL, enabled boolean NOT NULL);
CREATE TABLE built_in_servers (name text PRIMARY KEY, state text NOT NULL);
CREATE TABLE providers (
  name text PRIMARY KEY, kind text NOT NULL, url text NOT NULL, key text NOT NULL, models text NOT NULL);
CREATE TABLE chats_conv_records (
  conversation_id text PRIMARY KEY, scope text, updated_at timestamptz NOT NULL, title text, metadata text);

INSERT INTO sessions VALUES ('made-up-secret-session', 'made-up-secret-credential', 1800000000);
INSERT INTO feedback VALUES
  ('demo-1', 'reply-1', 'positive', 1798390800),
  ('demo-4', 'reply-2', 'negative', 1798650000);
INSERT INTO servers VALUES
  ('search', 'http://127.0.0.1:8932/mcp', false, '', true),
  ('time', 'http://127.0.0.1:8934/mcp', false, '', true),
  ('garden', 'https://garden.example/mcp?key=made-up-secret-address', false, 'made-up-secret-token', false);
INSERT INTO built_in_servers VALUES ('notes', 'off');
INSERT INTO tools VALUES
  ('clock', 'what_time_is_it', '1', '{}', 'always_allow', true),
  ('search', 'search', '2', '{}', 'always_allow', true),
  ('search', 'fetch_content', '3', '{}', 'needs_approval', true),
  ('time', 'get_current_time', '4', '{}', 'always_allow', true),
  ('time', 'convert_time', '5', '{}', 'needs_approval', false),
  ('garden', 'water_plants', '6', '{}', 'always_ask', true),
  ('garden', 'open_gate', '7', '{}', 'blocked', true);
INSERT INTO providers VALUES
  ('ollama', 'ollama', 'http://127.0.0.1:11434', '', '["qwen3.5:4b", "qwen3.5:9b"]'),
  ('openrouter', 'openrouter', 'https://openrouter.ai', 'made-up-secret-key', '["example/large"]');
INSERT INTO chats_conv_records VALUES
  ('demo-1', 'owner', '2026-12-27 17:00:00+00', 'Demo: a dinner for six', '{"model": "ollama/qwen3.5:4b"}'),
  ('demo-2', 'owner', '2026-12-28 09:15:00+00', 'Demo: names for a boat', '{"model": "ollama/qwen3.5:4b", "pinned": true}'),
  ('demo-3', 'owner', '2026-12-28 20:40:00+00', 'Demo: why is the sky blue', '{"model": "ollama/qwen3.5:9b"}'),
  ('demo-4', 'owner', '2026-12-30 17:00:00+00', 'Demo: a bicycle tour', '{"model": "ollama/qwen3.5:4b"}'),
  ('demo-5', 'owner', '2026-12-30 21:05:00+00', 'Demo: a poem about rain', '{"model": "openrouter/example/large", "archived": true}');
