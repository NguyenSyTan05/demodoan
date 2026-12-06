# Specialist vocabulary worker

For an existing PostgreSQL database, apply the three vocabulary migrations (012?014)
in filename order before deploying the student vocabulary API. A new installation
initialized with db.sql already has the tables and triggers. Start one separate process
with the same backend database configuration:

    python backend/learning_content_worker.py

The worker uses the existing MiniLM and NLLB models from the local Hugging Face cache,
and a Qwen model checked through the local OpenAI-compatible server. Configure the worker
with SUMMARY_LLM_BASE_URL (default http://127.0.0.1:11434/v1) and SUMMARY_LLM_MODEL
(default qwen2.5:7b). Files that have no searchable text remain downloadable.
Legacy .doc and .ppt files require a local LibreOffice installation on the worker
host (KEYWORD_LIBREOFFICE optionally points to its executable).

For an isolated run, use --once to drain ready work. After restoring an unavailable
model or converter, use --retry-failed to requeue failed items. The regular worker
handles transient errors with backoff and processes newly saved ended-session transcripts.


## Learning Notebook

Apply migrations 015 and 016 after the vocabulary migrations on an existing database.
The learning worker queues class and lesson notes when readable documents are indexed
or persisted STT becomes available after a lesson ends. It uses the existing local Qwen
configuration. Opening the page only reads cached, permission-checked sections.
Personal notes are account-scoped in PostgreSQL. An existing browser note is imported
without replacing a server copy.

## Optional OpenAI vocabulary explanations

Set OPENAI_API_KEY and KEYWORD_OPENAI_MODEL in the learning worker environment and
restart it to process the explanation queue. Choose a Chat Completions model supporting
structured outputs, for example gpt-4o-mini. This opt-in queue sends only the term and
its gloss to the OpenAI endpoint. It keeps its result separate from the original
lecture-backed definition and citation. Without both variables, the worker skips these
jobs and the course explanation remains available. Notebook jobs use the local model.
