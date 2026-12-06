BEGIN;

CREATE TABLE IF NOT EXISTS keyword_openai_explanations (
    keyword_id uuid PRIMARY KEY REFERENCES domain_keywords ON DELETE CASCADE,
    term_en text NOT NULL,
    term_vi text,
    provider_model text NOT NULL,
    explanation jsonb NOT NULL CHECK (jsonb_typeof(explanation)='object'),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION queue_keyword_explanation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.term_key IS NOT NULL THEN
            PERFORM queue_learning_content('keyword_explanation',NEW.keyword_id,interval '0');
        END IF;
    ELSIF NEW.term_key IS NOT NULL AND
        (NEW.term_en IS DISTINCT FROM OLD.term_en OR NEW.term_vi IS DISTINCT FROM OLD.term_vi) THEN
        PERFORM queue_learning_content('keyword_explanation',NEW.keyword_id,interval '0');
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS queue_keyword_explanation ON domain_keywords;
CREATE TRIGGER queue_keyword_explanation AFTER INSERT OR UPDATE OF term_en,term_vi ON domain_keywords
    FOR EACH ROW EXECUTE FUNCTION queue_keyword_explanation();
DROP TRIGGER IF EXISTS clear_keyword_explanation ON domain_keywords;
CREATE TRIGGER clear_keyword_explanation AFTER DELETE ON domain_keywords
    FOR EACH ROW EXECUTE FUNCTION clear_learning_notebook('keyword_explanation','keyword_id');

INSERT INTO learning_content_jobs(kind,target_id)
SELECT 'keyword_explanation',keyword_id FROM domain_keywords WHERE term_key IS NOT NULL
ON CONFLICT DO NOTHING;

COMMIT;
