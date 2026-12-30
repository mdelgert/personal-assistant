CREATE TABLE tools (
    server TEXT NOT NULL,
    name TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    definition TEXT NOT NULL,
    setting TEXT NOT NULL
        CHECK (setting IN ('always_allow', 'needs_approval', 'always_ask', 'blocked')),
    reviewed INTEGER NOT NULL CHECK (reviewed IN (0, 1)),
    PRIMARY KEY (server, name)
) STRICT;
