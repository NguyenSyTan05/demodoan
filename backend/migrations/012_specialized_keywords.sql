BEGIN;

ALTER TABLE domain_keywords
    ADD COLUMN IF NOT EXISTS session_id uuid REFERENCES sessions ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS term_key text,
    ADD COLUMN IF NOT EXISTS evidence_count integer NOT NULL DEFAULT 0 CHECK (evidence_count >= 0);

CREATE UNIQUE INDEX IF NOT EXISTS domain_keywords_session_term_idx
    ON domain_keywords(session_id, term_key) WHERE session_id IS NOT NULL AND term_key IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS domain_keywords_class_term_idx
    ON domain_keywords(class_id, term_key) WHERE session_id IS NULL AND term_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS domain_keyword_sources (
    source_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword_id uuid NOT NULL REFERENCES domain_keywords ON DELETE CASCADE,
    chunk_id uuid REFERENCES lecture_chunks ON DELETE CASCADE,
    transcript_id uuid REFERENCES transcripts ON DELETE CASCADE,
    file_id uuid REFERENCES lecture_files ON DELETE CASCADE,
    quotation text NOT NULL CHECK (length(quotation) BETWEEN 1 AND 1000),
    CHECK (num_nonnulls(chunk_id, transcript_id) = 1),
    UNIQUE (keyword_id, chunk_id),
    UNIQUE (keyword_id, transcript_id)
);

COMMIT;
