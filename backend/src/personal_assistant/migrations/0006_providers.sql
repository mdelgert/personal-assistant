CREATE TABLE providers (
    name TEXT PRIMARY KEY,
    kind TEXT NOT NULL
        CHECK (kind IN ('openai', 'anthropic', 'openrouter', 'ollama', 'compatible')),
    url TEXT NOT NULL,
    key TEXT NOT NULL,
    models TEXT NOT NULL
) STRICT;
CREATE TABLE preferences (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;
