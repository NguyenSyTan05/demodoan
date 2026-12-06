BEGIN;

CREATE TABLE IF NOT EXISTS student_lecture_notebooks (
    student_id uuid NOT NULL REFERENCES students ON DELETE CASCADE,
    class_id uuid NOT NULL REFERENCES classes ON DELETE CASCADE,
    session_id uuid REFERENCES sessions ON DELETE CASCADE,
    scope_id uuid GENERATED ALWAYS AS (COALESCE(session_id,class_id)) STORED,
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    saved jsonb CHECK (jsonb_typeof(saved)='object'),
    draft jsonb CHECK (jsonb_typeof(draft)='object'),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (student_id,class_id,scope_id)
);

COMMIT;
