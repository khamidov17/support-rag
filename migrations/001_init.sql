CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE documents (
    id           text PRIMARY KEY,
    source_type  text NOT NULL,
    title        text NOT NULL,
    url          text,
    category     text NOT NULL DEFAULT '',
    content      text NOT NULL,
    content_hash text NOT NULL,
    metadata     jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE chunks (
    id            bigserial PRIMARY KEY,
    document_id   text NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    strategy      text NOT NULL,
    ordinal       int NOT NULL,
    text          text NOT NULL,
    heading_path  text,
    char_start    int,
    char_end      int,
    token_count   int,
    embedding     vector(384),
    metadata      jsonb NOT NULL DEFAULT '{}'::jsonb,
    tsv           tsvector GENERATED ALWAYS AS
                  (to_tsvector('english', coalesce(heading_path, '') || ' ' || text)) STORED,
    UNIQUE (document_id, strategy, ordinal)
);

CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_tsv_gin ON chunks USING gin (tsv);
CREATE INDEX chunks_strategy_idx ON chunks (strategy);

CREATE TABLE ingest_jobs (
    id          uuid PRIMARY KEY,
    document_id text,
    status      text NOT NULL,
    error       text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

CREATE TABLE queries (
    id          uuid PRIMARY KEY,
    question    text NOT NULL,
    strategy    text,
    rerank      boolean,
    answer      text,
    abstained   boolean,
    citations   jsonb,
    latency_ms  jsonb,
    tokens      jsonb,
    cost_usd    numeric,
    created_at  timestamptz NOT NULL DEFAULT now()
);
