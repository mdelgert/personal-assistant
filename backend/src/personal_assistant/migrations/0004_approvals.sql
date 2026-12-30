CREATE TABLE approvals (
    chat_id TEXT NOT NULL,
    call_id TEXT NOT NULL,
    server TEXT NOT NULL,
    tool TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    arguments TEXT NOT NULL,
    offer_always INTEGER NOT NULL CHECK (offer_always IN (0, 1)),
    expires_at REAL NOT NULL,
    used INTEGER NOT NULL DEFAULT 0 CHECK (used IN (0, 1)),
    PRIMARY KEY (chat_id, call_id)
) STRICT;
