CREATE TABLE servers (
    name TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    trusted INTEGER NOT NULL CHECK (trusted IN (0, 1))
) STRICT;
