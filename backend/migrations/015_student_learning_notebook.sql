BEGIN;

ALTER TABLE learning_content_jobs DROP CONSTRAINT IF EXISTS learning_content_jobs_kind_check;
ALTER TABLE learning_content_jobs ADD CONSTRAINT learning_content_jobs_kind_check
    CHECK (kind IN ('file','class','session','notebook_class','notebook_session','keyword_explanation'));

CREATE TABLE IF NOT EXISTS learning_notebook_passages (
    note_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind text NOT NULL CHECK (kind IN ('notebook_class','notebook_session')),
    target_id uuid NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('document','transcript')),
    source_id uuid NOT NULL,
    part integer NOT NULL CHECK (part>0),
    content_hash text NOT NULL,
    class_id uuid NOT NULL REFERENCES classes ON DELETE CASCADE,
    session_id uuid REFERENCES sessions ON DELETE CASCADE,
    chunk_id uuid REFERENCES lecture_chunks ON DELETE CASCADE,
    transcript_id uuid REFERENCES transcripts ON DELETE CASCADE,
    file_id uuid REFERENCES lecture_files ON DELETE CASCADE,
    quotation text CHECK (length(quotation) BETWEEN 8 AND 1000),
    section jsonb CHECK (jsonb_typeof(section)='object'),
    CHECK ((section IS NULL)=(quotation IS NULL)),
    CHECK ((kind='notebook_session' AND session_id=target_id AND session_id IS NOT NULL)
        OR (kind='notebook_class' AND session_id IS NULL AND class_id=target_id)),
    CHECK ((source_type='document' AND chunk_id IS NOT NULL AND chunk_id=source_id AND transcript_id IS NULL)
        OR (source_type='transcript' AND transcript_id IS NOT NULL AND transcript_id=source_id AND chunk_id IS NULL)),
    UNIQUE (kind,target_id,source_type,source_id,part),
    FOREIGN KEY (kind,target_id) REFERENCES learning_content_jobs ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS notebook_passages_scope_idx
    ON learning_notebook_passages(class_id,session_id) WHERE section IS NOT NULL;

CREATE TABLE IF NOT EXISTS student_vocabulary_notes (
    student_id uuid NOT NULL REFERENCES students ON DELETE CASCADE,
    class_id uuid NOT NULL REFERENCES classes ON DELETE CASCADE,
    keyword_id uuid NOT NULL REFERENCES domain_keywords ON DELETE CASCADE,
    points jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(points)='array'),
    personal text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (student_id,class_id,keyword_id)
);

CREATE OR REPLACE FUNCTION queue_learning_notebook()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM queue_learning_content('notebook_' || NEW.kind,NEW.target_id,
        greatest(interval '3 seconds', NEW.available_at-clock_timestamp()));
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS queue_learning_notebook ON learning_content_jobs;
CREATE TRIGGER queue_learning_notebook AFTER INSERT OR UPDATE OF revision ON learning_content_jobs
    FOR EACH ROW WHEN (NEW.kind IN ('class','session')) EXECUTE FUNCTION queue_learning_notebook();

INSERT INTO learning_content_jobs(kind,target_id)
SELECT 'notebook_' || j.kind,j.target_id FROM learning_content_jobs j
WHERE (j.kind='class' AND EXISTS (SELECT 1 FROM classes c WHERE c.class_id=j.target_id))
   OR (j.kind='session' AND EXISTS (SELECT 1 FROM sessions s WHERE s.session_id=j.target_id))
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION clear_learning_notebook()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM learning_content_jobs
    WHERE kind=TG_ARGV[0] AND target_id=(to_jsonb(OLD)->>TG_ARGV[1])::uuid;
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS clear_class_notebook ON classes;
CREATE TRIGGER clear_class_notebook AFTER DELETE ON classes
    FOR EACH ROW EXECUTE FUNCTION clear_learning_notebook('notebook_class','class_id');
DROP TRIGGER IF EXISTS clear_session_notebook ON sessions;
CREATE TRIGGER clear_session_notebook AFTER DELETE ON sessions
    FOR EACH ROW EXECUTE FUNCTION clear_learning_notebook('notebook_session','session_id');

COMMIT;
