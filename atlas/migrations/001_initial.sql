CREATE TABLE countries (
    iso2 VARCHAR PRIMARY KEY,
    qid VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    region VARCHAR NOT NULL,
    wikis VARCHAR[] NOT NULL
);

CREATE TABLE forces (
    id VARCHAR PRIMARY KEY,
    layer VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    summary VARCHAR NOT NULL
);

CREATE TABLE seasons (
    id VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL,
    half VARCHAR NOT NULL,
    theme VARCHAR NOT NULL
);

CREATE TABLE hotspots (
    qid VARCHAR PRIMARY KEY,
    country VARCHAR NOT NULL,
    label VARCHAR,
    enwiki_title VARCHAR,
    lat DOUBLE NOT NULL,
    lon DOUBLE NOT NULL,
    kind VARCHAR,
    sitelinks INTEGER,
    pageviews_12m BIGINT,
    has_wikivoyage BOOLEAN,
    is_whs BOOLEAN,
    lang_gap DOUBLE,
    pageviews_pct DOUBLE,
    sitelinks_pct DOUBLE,
    lang_gap_pct DOUBLE,
    base_score DOUBLE,
    basin_id BIGINT,
    main_basin_id BIGINT,
    outlet_sea VARCHAR,
    half VARCHAR,
    endo INTEGER,
    lastrevid BIGINT,
    synced_at TIMESTAMP
);

CREATE TABLE hotspot_season (
    qid VARCHAR NOT NULL,
    season_id VARCHAR NOT NULL,
    system_id VARCHAR,
    season_fit DOUBLE,
    visibility_pct DOUBLE,
    research_depth DOUBLE,
    season_score DOUBLE,
    shortlisted BOOLEAN DEFAULT FALSE,
    enrichment JSON,
    PRIMARY KEY (qid, season_id)
);

CREATE TABLE questions (
    id VARCHAR PRIMARY KEY,
    qid VARCHAR NOT NULL,
    season_id VARCHAR NOT NULL,
    system_id VARCHAR,
    text VARCHAR NOT NULL,
    hook VARCHAR,
    forces VARCHAR[],
    embedded_assumptions JSON,
    positivity INTEGER,
    est_depth INTEGER,
    novelty DOUBLE,
    score DOUBLE,
    score_components JSON,
    embedding FLOAT[],
    run_id BIGINT,
    created_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE triage (
    question_id VARCHAR PRIMARY KEY,
    decision VARCHAR NOT NULL CHECK (decision IN ('keep', 'skip', 'later')),
    note VARCHAR,
    score_components JSON,
    decided_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE subquestions (
    id VARCHAR PRIMARY KEY,
    question_id VARCHAR NOT NULL,
    kind VARCHAR NOT NULL CHECK (kind IN ('sub', 'assumption', 'openalex_query')),
    position INTEGER NOT NULL,
    text VARCHAR NOT NULL
);

CREATE TABLE sources (
    id VARCHAR PRIMARY KEY,
    question_id VARCHAR NOT NULL,
    url VARCHAR NOT NULL,
    title VARCHAR,
    lang VARCHAR,
    family VARCHAR NOT NULL,
    family_rule VARCHAR,
    oldid BIGINT,
    license VARCHAR,
    content_hash VARCHAR,
    text_path VARCHAR,
    robots_ok BOOLEAN,
    wayback_url VARCHAR,
    fetched_at TIMESTAMP
);

CREATE TABLE chunks (
    id VARCHAR PRIMARY KEY,
    source_id VARCHAR NOT NULL,
    position INTEGER NOT NULL,
    heading VARCHAR,
    text VARCHAR NOT NULL,
    tokens INTEGER,
    relevance DOUBLE,
    embedding FLOAT[]
);

CREATE TABLE claims (
    id VARCHAR PRIMARY KEY,
    question_id VARCHAR NOT NULL,
    chunk_id VARCHAR NOT NULL,
    text VARCHAR NOT NULL,
    quote VARCHAR NOT NULL,
    source_span VARCHAR NOT NULL,
    match_score DOUBLE,
    quote_en VARCHAR,
    relevance INTEGER,
    group_id VARCHAR,
    embedding FLOAT[],
    run_id BIGINT
);

CREATE TABLE claim_groups (
    id VARCHAR PRIMARY KEY,
    question_id VARCHAR NOT NULL,
    summary VARCHAR NOT NULL,
    status VARCHAR NOT NULL CHECK (status IN ('solid', 'conflicting', 'single_source')),
    families VARCHAR[],
    conflict_note VARCHAR
);

CREATE TABLE dossiers (
    question_id VARCHAR PRIMARY KEY,
    point_id VARCHAR,
    md_path VARCHAR NOT NULL,
    json_path VARCHAR NOT NULL,
    run_id BIGINT,
    created_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE links (
    from_id VARCHAR NOT NULL,
    to_id VARCHAR NOT NULL,
    kind VARCHAR NOT NULL CHECK (kind IN ('deeper', 'wider', 'upstream', 'downstream', 'twin')),
    status VARCHAR NOT NULL DEFAULT 'suggested' CHECK (status IN ('suggested', 'accepted', 'rejected')),
    source_claim_id VARCHAR,
    PRIMARY KEY (from_id, to_id, kind)
);

CREATE TABLE points (
    point_id VARCHAR PRIMARY KEY,
    pin_lat DOUBLE NOT NULL,
    pin_lon DOUBLE NOT NULL,
    river_lat DOUBLE,
    river_lon DOUBLE,
    aoi JSON,
    viewpoints JSON,
    flags JSON
);

CREATE TABLE data_facts (
    id VARCHAR PRIMARY KEY,
    point_id VARCHAR NOT NULL,
    text VARCHAR NOT NULL,
    dataset VARCHAR NOT NULL,
    as_of DATE
);

CREATE TABLE entries (
    slug VARCHAR PRIMARY KEY,
    question_id VARCHAR,
    point_id VARCHAR,
    status VARCHAR NOT NULL CHECK (status IN ('draft', 'edited', 'verified', 'approved', 'published', 're-verify')),
    path VARCHAR NOT NULL,
    content_hash VARCHAR,
    verified_hash VARCHAR,
    approved_hash VARCHAR,
    published_at TIMESTAMP
);

CREATE SEQUENCE entry_events_seq;

CREATE TABLE entry_events (
    id BIGINT PRIMARY KEY DEFAULT nextval('entry_events_seq'),
    slug VARCHAR NOT NULL,
    from_status VARCHAR,
    to_status VARCHAR NOT NULL,
    content_hash VARCHAR,
    reason VARCHAR,
    event_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE verify_reports (
    id VARCHAR PRIMARY KEY,
    slug VARCHAR NOT NULL,
    content_hash VARCHAR NOT NULL,
    path VARCHAR NOT NULL,
    sentences INTEGER,
    unsupported INTEGER,
    run_id BIGINT,
    created_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE advice (
    country VARCHAR NOT NULL,
    fetched_at TIMESTAMP NOT NULL,
    alert_status VARCHAR[],
    summary VARCHAR,
    url VARCHAR,
    PRIMARY KEY (country, fetched_at)
);

CREATE TABLE advice_decisions (
    slug VARCHAR NOT NULL,
    decided_at TIMESTAMP NOT NULL DEFAULT current_timestamp,
    decision VARCHAR NOT NULL CHECK (decision IN ('ok', 'avoid')),
    advice_fetched_at TIMESTAMP,
    quote VARCHAR,
    PRIMARY KEY (slug, decided_at)
);

CREATE SEQUENCE runs_seq;

CREATE TABLE runs (
    id BIGINT PRIMARY KEY DEFAULT nextval('runs_seq'),
    step VARCHAR NOT NULL,
    entity VARCHAR NOT NULL,
    input_hash VARCHAR NOT NULL,
    prompt_version VARCHAR,
    model VARCHAR,
    status VARCHAR NOT NULL CHECK (status IN ('ok', 'error')),
    started_at TIMESTAMP NOT NULL,
    duration_s DOUBLE,
    prompt_tokens INTEGER,
    output_tokens INTEGER,
    output JSON,
    error VARCHAR
);

CREATE INDEX runs_key ON runs (step, entity, input_hash);
