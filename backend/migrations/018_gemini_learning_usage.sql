BEGIN;

CREATE TABLE IF NOT EXISTS gemini_learning_requests (
    request_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_scope text NOT NULL,
    model text NOT NULL,
    feature text NOT NULL CHECK (feature IN ('vocabulary','notebook')),
    class_id uuid REFERENCES classes ON DELETE SET NULL,
    session_id uuid REFERENCES sessions ON DELETE SET NULL,
    input_hash text NOT NULL CHECK (length(input_hash)=64),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state text NOT NULL DEFAULT 'calling' CHECK (state IN ('calling','complete','failed')),
    reserved_input integer NOT NULL CHECK (reserved_input>0),
    input_tokens integer CHECK (input_tokens>=0),
    output_tokens integer CHECK (output_tokens>=0),
    thinking_tokens integer CHECK (thinking_tokens>=0),
    total_tokens integer CHECK (total_tokens>=0),
    error_code text,
    retry_at timestamptz,
    response jsonb CHECK (jsonb_typeof(response)='object')
);

CREATE INDEX IF NOT EXISTS gemini_learning_quota_idx
    ON gemini_learning_requests(project_scope,started_at DESC);
CREATE INDEX IF NOT EXISTS gemini_learning_cache_idx
    ON gemini_learning_requests(project_scope,class_id,feature,input_hash,started_at DESC);

CREATE OR REPLACE FUNCTION clear_detached_gemini_cache()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.response := NULL;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS clear_detached_gemini_cache ON gemini_learning_requests;
CREATE TRIGGER clear_detached_gemini_cache
    BEFORE UPDATE OF class_id,session_id ON gemini_learning_requests
    FOR EACH ROW WHEN (NEW.class_id IS DISTINCT FROM OLD.class_id OR NEW.session_id IS DISTINCT FROM OLD.session_id)
    EXECUTE FUNCTION clear_detached_gemini_cache();

COMMIT;
