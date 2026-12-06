BEGIN;

ALTER TABLE gemini_learning_requests
    DROP CONSTRAINT IF EXISTS gemini_learning_requests_feature_check,
    ADD CONSTRAINT gemini_learning_requests_feature_check
    CHECK (feature IN ('vocabulary', 'notebook', 'confusion_summary'));

COMMIT;
