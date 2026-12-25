-- Texts cut into chunks, each with its embedding: a list of numbers that stands for its meaning.
-- The vector has no fixed length, because the length depends on the model, which is a setting.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS chunks (
    source_id       TEXT NOT NULL,      -- a trial number, or the web address of a press release
    position        INTEGER NOT NULL,   -- 0 for the first chunk of a text, then 1, 2, ...
    text            TEXT NOT NULL,
    model           TEXT NOT NULL,      -- vectors from two different models cannot be compared
    embedding       VECTOR NOT NULL,
    PRIMARY KEY (source_id, position)
);
