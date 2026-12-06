# Gemini Free Tier for ClassBridge learning content

The standalone learning worker can use the Gemini Developer API through the official
`google-genai` SDK. Existing document indexing, scope jobs, student endpoints and source ACLs still apply. The backend publishes one vocabulary collection and
one AI notebook per lesson; both are reused on student reads.

## Configure and run

1. In [Google AI Studio](https://aistudio.google.com/rate-limit), verify the project's Free
   Tier and active limits for both models. Keep Billing disabled. Set
   `GEMINI_FREE_TIER_CONFIRMED=1` only after verifying the project. If limits are lower
   than the defaults in `.env.example`, lower the corresponding settings.
2. Install `backend/requirements.txt` and apply migration
   `018_gemini_learning_usage.sql` after the existing learning migrations. Set a stable
   `GEMINI_PROJECT_SCOPE` shared by all workers accessing the same Google project. This is a
   local quota label, never sent to Google. Give every worker using this project the same
   settings and database. The application cannot see consumption from other clients.
3. Put the key in a server secret or an ignored `backend/.env`, and only on hosts running
   the learning worker. Set `LEARNING_AI_PROVIDER=gemini` and `GEMINI_MODEL=gemini-3.5-flash-lite`. For the verified second Free
   Tier option, set `GEMINI_FALLBACK_MODEL=gemini-3.1-flash-lite`. These settings have no
   default model. Provider-level throttling pauses the shared queue instead of switching models
   to circumvent quota. Set `GEMINI_QWEN_FALLBACK=1` to allow the already configured loopback
   Qwen fallback. When this switch is off, provider errors are recorded and quota-bound
   jobs wait in the queue. Up to three approved passages share one request per feature.
4. The default `GEMINI_SOURCE_POLICY=approved` requires approved class UUIDs and either approved
   lecture file UUIDs or approved transcript session UUIDs. Set `GEMINI_SOURCE_POLICY=eligible`
   only when every eligible source is approved for Google Free Tier processing. That mode
   selects visible indexed documents in active classes and retained STT from live and ended sessions.
   Each passage is still checked against the current file, session, class and exact stored text. Google
   may use Free Tier content to improve its products, as described in its
   [terms](https://aistudio.google.com/docs/terms). Class membership or material visibility
   alone does not grant permission to send data to Google. The privacy filter removes common
   contact and credential patterns; names written in free text and other sensitive material
   still require a source review.
5. From `backend`, run the configured learning worker lanes as usual. Run
   `python gemini_learning_report.py` to see the remaining Pacific-day budget and measured
   token totals by model, function, class, and lesson. The caps cover all attempted
   generation calls, including retries and both Gemini models. Output tokens exclude
   thinking tokens, which are shown separately where Google reports them. The total
   uses Google's API metadata. Empty token fields on failed requests are not estimates.

The worker sends bounded plain-text passages from the existing index. The index splits
documents and persisted transcripts. Gemini evaluates relevance within the screened topic and
passages. Explicit Qwen mode and fallback retain the local relevance model. Identical screened passages share one entry in a batch. Exact repeated requests reuse the
lesson-scoped PostgreSQL cache. When the lesson has source types available, a screened
excerpt of each provides context. Evidence must still come from the passage being processed.
Quotes are checked against their original passage before publishing.
The queue waits when the project reaches its budget. The minimum delay on a remote 429 is
one minute, or longer when the provider supplies a retry delay. Project-wide reservations
use PostgreSQL transactions. The input token budget uses a conservative estimate before
a request and the measured prompt token count when the response is available.

Live sessions are checked every 30 seconds by the learning worker. It schedules a lesson after
three new lecturer STT rows settle, or after two minutes for a smaller tail. A completed
live job has a 90-second cooldown, and quota and retry deadlines are respected. The
existing end-of-session trigger still queues remaining saved STT. No Gemini requests
are made by Room or the STT persistence endpoint.

No manual reprocessing is required for new imports. Previously processed lesson content
continues to be reused. Gemini is only available to new or changed passages that are approved
for export. Remaining unapproved passages wait for approval in Gemini mode. For local-only
processing, explicitly set `LEARNING_AI_PROVIDER=qwen`. The configuration does not enable uploads, search grounding, Vertex AI or Billing.

## Glossary details

Opening a source-backed term requests a bilingual explanation in the existing
`keyword_explanation` queue. The UI reads the existing glossary entry while the
worker prepares the detail. Quote verification, source visibility and Gemini
quota still apply. The shared Gemini request ledger caches identical prompts;
the existing explanation table stores one published result per term. Its
source fingerprint takes the term, lesson, evidence and explanation version
into account. Increment `VERSION` in `gemini_keyword_explanations.py` when a
detail format or quality-policy change needs to refresh existing explanations.

## Other AI features reviewed

- **Lecture summary** uses `ai-service/modules/summary/summarizer.py` and the existing
  summary store. A future opt-in could reuse verified summary sections in a background job.
- **Chatbot** uses `ai-service/modules/rag_chatbot/service.py` and the student/lecturer scope
  established by its route. A future opt-in would need separate privacy and rate controls
  because student prompts are interactive and may contain personal information.
- **Review questions** can be proposed from approved lesson evidence, with lecturer review.
  The existing live quick-question routes create and publish quizzes and remain independent.
