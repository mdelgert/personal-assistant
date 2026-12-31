-- The table of providers stays as it was, so the version before this one can still use it.
-- own: its address is the server's setting, PA_OLLAMA_URL, whatever the table says.
-- new: nothing was chosen yet. Once Ollama answers, all it has is chosen.
-- off: its models are not offered.
CREATE TABLE provider_notes (
    name TEXT NOT NULL,
    note TEXT NOT NULL CHECK (note IN ('own', 'new', 'off')),
    PRIMARY KEY (name, note)
) STRICT;
INSERT INTO provider_notes
SELECT free.name, 'own'
FROM (
    SELECT 1 AS place, 'ollama' AS name
    UNION ALL SELECT 2, 'ollama-here'
    UNION ALL SELECT 3, 'ollama-here-2'
) AS free
WHERE free.name NOT IN (SELECT name FROM providers)
ORDER BY free.place
LIMIT 1;
INSERT INTO provider_notes SELECT name, 'new' FROM provider_notes;
INSERT INTO providers
SELECT name, 'ollama', 'http://127.0.0.1:11434/v1', '', '[]' FROM provider_notes WHERE note = 'own';
