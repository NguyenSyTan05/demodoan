-- Exam material attached to a lecturer's quiz or exam schedule.
CREATE TABLE IF NOT EXISTS assessment_contents (
    schedule_id UUID PRIMARY KEY
        REFERENCES class_schedules(schedule_id) ON DELETE CASCADE,
    content_mode VARCHAR(10) NOT NULL
        CHECK (content_mode IN ('FILE', 'AI')),
    question_type VARCHAR(20) NOT NULL
        CHECK (question_type IN ('MULTIPLE_CHOICE', 'ESSAY', 'MIXED')),
    file_name TEXT,
    file_mime_type TEXT,
    file_data BYTEA,
    questions JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_assessment_contents_payload CHECK (
        (content_mode = 'FILE'
            AND question_type IN ('MULTIPLE_CHOICE', 'ESSAY')
            AND file_name IS NOT NULL
            AND file_mime_type IS NOT NULL
            AND file_data IS NOT NULL
            AND questions IS NULL)
        OR
        (content_mode = 'AI'
            AND file_name IS NULL
            AND file_mime_type IS NULL
            AND file_data IS NULL
            AND questions IS NOT NULL
            AND jsonb_typeof(questions) = 'array')
    )
);
