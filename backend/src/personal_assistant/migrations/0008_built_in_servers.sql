-- Only those the owner turned off or removed.
CREATE TABLE built_in_servers (
    name TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK (state IN ('off', 'removed'))
) STRICT;
