BEGIN;

CREATE TABLE IF NOT EXISTS learning_content_jobs (
    kind text NOT NULL CHECK (kind IN ('file','session','class')),
    target_id uuid NOT NULL,
    revision bigint NOT NULL DEFAULT 1,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','running','complete','failed')),
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    lease_token uuid,
    lease_until timestamptz,
    error_code text,
    PRIMARY KEY (kind, target_id)
);

CREATE INDEX IF NOT EXISTS learning_content_ready_idx
    ON learning_content_jobs(available_at) WHERE status IN ('pending','running');

CREATE OR REPLACE FUNCTION queue_learning_content(job_kind text, target uuid, delay_for interval)
RETURNS void LANGUAGE sql AS $$
    INSERT INTO learning_content_jobs(kind,target_id,available_at)
    VALUES (job_kind,target,clock_timestamp()+delay_for)
    ON CONFLICT (kind,target_id) DO UPDATE SET
        revision=learning_content_jobs.revision+1, status='pending', attempts=0,
        available_at=EXCLUDED.available_at, lease_token=NULL, lease_until=NULL, error_code=NULL;
$$;

CREATE OR REPLACE FUNCTION keyword_document_candidate(f lecture_files)
RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
    SELECT f.visibility IN ('CLASS','PUBLIC') AND f.storage_type='BYTEA'
        AND f.file_category IN ('LECTURE','SLIDE')
        AND lower(f.file_name) ~ '[.](pptx?|docx?|pdf)$';
$$;

CREATE OR REPLACE FUNCTION queue_keyword_document()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='UPDATE' THEN
        IF NEW.file_data IS DISTINCT FROM OLD.file_data OR NEW.file_name IS DISTINCT FROM OLD.file_name THEN
            DELETE FROM lecture_chunks WHERE file_id=OLD.file_id AND slide_id IS NULL AND transcript_id IS NULL;
        END IF;
    END IF;
    IF keyword_document_candidate(NEW) THEN
        PERFORM queue_learning_content('file',NEW.file_id,interval '0');
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS queue_keyword_document ON lecture_files;
CREATE TRIGGER queue_keyword_document
    AFTER INSERT OR UPDATE OF file_data,file_name,visibility,class_id,session_id,file_category,storage_type ON lecture_files
    FOR EACH ROW EXECUTE FUNCTION queue_keyword_document();

INSERT INTO learning_content_jobs(kind,target_id)
SELECT 'file',f.file_id FROM lecture_files f WHERE keyword_document_candidate(f)
ON CONFLICT DO NOTHING;

COMMIT;
