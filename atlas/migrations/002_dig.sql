CREATE TABLE claim_rejections (
    question_id VARCHAR NOT NULL,
    chunk_id VARCHAR NOT NULL,
    claim VARCHAR NOT NULL,
    quote VARCHAR,
    reason VARCHAR NOT NULL,
    score DOUBLE,
    run_id BIGINT,
    logged_at TIMESTAMP DEFAULT current_timestamp
);

ALTER TABLE claim_groups ADD COLUMN position INTEGER;
ALTER TABLE claim_groups ADD COLUMN topic VARCHAR;
