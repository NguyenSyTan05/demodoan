BEGIN;

ALTER TABLE transcripts ADD COLUMN IF NOT EXISTS keyword_bound_file_id uuid;
UPDATE transcripts SET keyword_bound_file_id=file_id
WHERE file_id IS NOT NULL AND keyword_bound_file_id IS NULL AND source_type='STT';

CREATE OR REPLACE FUNCTION remember_keyword_transcript_file()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='UPDATE' THEN
        NEW.keyword_bound_file_id=COALESCE(NEW.file_id,OLD.keyword_bound_file_id,OLD.file_id);
    ELSE
        NEW.keyword_bound_file_id=NEW.file_id;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS remember_keyword_transcript_file ON transcripts;
CREATE TRIGGER remember_keyword_transcript_file BEFORE INSERT OR UPDATE OF file_id ON transcripts
    FOR EACH ROW WHEN (NEW.source_type='STT') EXECUTE FUNCTION remember_keyword_transcript_file();

CREATE TABLE IF NOT EXISTS keyword_processed_passages (
    kind text NOT NULL,
    target_id uuid NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('document','transcript')),
    source_id uuid NOT NULL,
    part integer NOT NULL,
    content_hash text NOT NULL,
    PRIMARY KEY (kind,target_id,source_type,source_id,part),
    FOREIGN KEY (kind,target_id) REFERENCES learning_content_jobs ON DELETE CASCADE
);

CREATE OR REPLACE FUNCTION queue_keyword_transcript()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- Live STT only checks the session row. Ending the session queues its saved STT history.
    IF EXISTS (SELECT 1 FROM sessions WHERE session_id=NEW.session_id AND status='ENDED') THEN
        PERFORM queue_learning_content('session',NEW.session_id,interval '45 seconds');
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS queue_keyword_transcript ON transcripts;
CREATE TRIGGER queue_keyword_transcript
    AFTER INSERT OR UPDATE OF original_text,file_id ON transcripts
    FOR EACH ROW WHEN (NEW.source_type='STT')
    EXECUTE FUNCTION queue_keyword_transcript();

CREATE OR REPLACE FUNCTION queue_keyword_session_end()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM transcripts WHERE session_id=NEW.session_id AND source_type='STT') THEN
        PERFORM queue_learning_content('session',NEW.session_id,interval '45 seconds');
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS queue_keyword_session_end ON sessions;
CREATE TRIGGER queue_keyword_session_end AFTER UPDATE OF status ON sessions
    FOR EACH ROW WHEN (NEW.status='ENDED' AND OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION queue_keyword_session_end();

CREATE OR REPLACE FUNCTION clear_keyword_jobs()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM learning_content_jobs
    WHERE kind=TG_ARGV[0] AND target_id=(to_jsonb(OLD)->>TG_ARGV[1])::uuid;
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS clear_keyword_file_jobs ON lecture_files;
CREATE TRIGGER clear_keyword_file_jobs AFTER DELETE ON lecture_files
    FOR EACH ROW EXECUTE FUNCTION clear_keyword_jobs('file','file_id');
DROP TRIGGER IF EXISTS clear_keyword_session_jobs ON sessions;
CREATE TRIGGER clear_keyword_session_jobs AFTER DELETE ON sessions
    FOR EACH ROW EXECUTE FUNCTION clear_keyword_jobs('session','session_id');
DROP TRIGGER IF EXISTS clear_keyword_class_jobs ON classes;
CREATE TRIGGER clear_keyword_class_jobs AFTER DELETE ON classes
    FOR EACH ROW EXECUTE FUNCTION clear_keyword_jobs('class','class_id');

INSERT INTO learning_content_jobs(kind,target_id)
SELECT 'session',s.session_id FROM sessions s JOIN classes c USING(class_id)
WHERE s.status='ENDED' AND c.status='ACTIVE'
    AND EXISTS (SELECT 1 FROM transcripts t WHERE t.session_id=s.session_id AND t.source_type='STT')
ON CONFLICT DO NOTHING;

INSERT INTO learning_content_jobs(kind,target_id)
SELECT DISTINCT CASE WHEN f.session_id IS NULL THEN 'class' ELSE 'session' END,
    COALESCE(f.session_id,f.class_id)
FROM lecture_files f JOIN lecture_chunks lc USING(file_id)
WHERE keyword_document_candidate(f) AND lc.chunk_text<>''
ON CONFLICT DO NOTHING;

COMMIT;
