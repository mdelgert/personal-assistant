CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    credential TEXT NOT NULL,
    expires_at REAL NOT NULL
) STRICT;
