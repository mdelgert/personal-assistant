CREATE TABLE feedback (
    chat_id TEXT NOT NULL,
    reply_id TEXT NOT NULL,
    rating TEXT NOT NULL CHECK (rating IN ('positive', 'negative')),
    created_at REAL NOT NULL,
    PRIMARY KEY (chat_id, reply_id)
) STRICT;
