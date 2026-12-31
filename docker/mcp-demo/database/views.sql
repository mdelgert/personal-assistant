-- What a chat may read of the app's own data in PostgreSQL: these views, and nothing else. Run it once, as the user that
-- owns the app's tables. The new user chat_reader can't sign in until you give it a password.
-- app_data.py has the same for SQLite.
CREATE SCHEMA readable;
CREATE VIEW readable.chats AS
  SELECT conversation_id AS id, title, metadata::json ->> 'model' AS model, updated_at,
    coalesce((metadata::json ->> 'archived')::boolean, false) AS archived,
    coalesce((metadata::json ->> 'pinned')::boolean, false) AS pinned
  FROM chats_conv_records WHERE scope = 'owner';
CREATE VIEW readable.tools AS
  SELECT server, name, setting,
    server NOT IN (SELECT name FROM servers WHERE NOT enabled)
      AND server NOT IN (SELECT name FROM built_in_servers) AS server_is_on
  FROM tools;
CREATE VIEW readable.servers AS SELECT name, trusted, enabled, token <> '' AS has_token FROM servers;
CREATE VIEW readable.providers AS SELECT name, kind, models, key <> '' AS has_key FROM providers;
CREATE VIEW readable.feedback AS
  SELECT chat_id, reply_id, rating, to_timestamp(created_at) AS created_at FROM feedback;

CREATE ROLE chat_reader LOGIN CONNECTION LIMIT 10;
ALTER ROLE chat_reader SET default_transaction_read_only = on;
ALTER ROLE chat_reader SET statement_timeout = '10s';
ALTER ROLE chat_reader SET search_path = readable;
GRANT USAGE ON SCHEMA readable TO chat_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA readable TO chat_reader;
