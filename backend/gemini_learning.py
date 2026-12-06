"""Opt-in Gemini Developer API for vocabulary and notebook background jobs."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import cached_property
import hashlib
import json
import logging
import os
import re
from uuid import UUID

from sqlalchemy import text

from extensions import db
from live_learning_transcripts import TRANSCRIPT_SETTLE_SECONDS

from gemini_learning_quota import GeminiDeferred, GeminiUnavailable, cached_response, record_result, reserve

LOGGER = logging.getLogger(__name__)
GEMINI_BATCH_SIZE = 3

FREE_MODELS = frozenset({"gemini-3.5-flash-lite","gemini-3.1-flash-lite"})
PRIVATE_DOCUMENT = re.compile(r"\b(?:curriculum vitae|cover letter|medical record|student roster|date of birth|căn cước|bệnh án|ngày sinh)\b",re.I)
PRIVATE_PATTERNS = (
    re.compile(r"\b[\w.+%-]+@[\w.-]+\.[A-Z]{2,}\b",re.I),
    re.compile(r"\b(?:https?://|www\.)\S+",re.I),
    re.compile(r"(?<!\w)(?:\+?\d[ .()\-]?){9,15}(?!\d)"),
    re.compile(r"(?im)\b(?:họ (?:và )?tên|full name|student name|student id|mã sinh viên|mssv|địa chỉ|address)\s*[:=][^\n;]+"),
    re.compile(r"(?i)\b(?:AIza[\w-]{30,}|AQ\.[\w-]{20,}|(?:sk|ghp)-[\w-]{20,})\b"),
)
# Reject instead of truncating evidence mid-sentence. Workers already use bounded source passages.


def screened_text(value, limit):
    if not isinstance(value,str) or len(value)>limit or PRIVATE_DOCUMENT.search(value):
        return ""
    for pattern in PRIVATE_PATTERNS:
        value = pattern.sub("[redacted]",value)
    return value.strip()


def screened_schema(value):
    # Gemini documents a subset of JSON Schema. String lengths are checked by the local validators.
    if isinstance(value,list):
        return [screened_schema(item) for item in value]
    if isinstance(value,dict):
        return {name:screened_schema(item) for name,item in value.items() if name not in {"maxLength","maxItems"}}
    return value


def ids(name):
    return frozenset(str(UUID(part.strip())) for part in os.getenv(name,"").split(",") if part.strip())


def limit(name, ceiling):
    value = int(os.getenv(name,str(ceiling)))
    if value<1:
        raise ValueError(name)
    return min(value,ceiling)


@dataclass(frozen=True)
class GeminiConfig:
    key: str = field(repr=False)
    model: str
    project: str
    fallback_model: str
    classes: frozenset
    files: frozenset
    transcript_sessions: frozenset
    rpm: int
    tpm: int
    rpd: int
    fallback: bool
    source_policy: str = "approved"

    @classmethod
    def from_environment(cls):
        if os.getenv("GEMINI_FREE_TIER_CONFIRMED")!="1":
            return None
        key = os.getenv("GEMINI_API_KEY","").strip()
        model = os.getenv("GEMINI_MODEL","").strip().removeprefix("models/")
        fallback_model = os.getenv("GEMINI_FALLBACK_MODEL","").strip().removeprefix("models/")
        project = os.getenv("GEMINI_PROJECT_SCOPE","").strip()
        classes = ids("GEMINI_ALLOWED_CLASS_IDS")
        files = ids("GEMINI_ALLOWED_FILE_IDS")
        transcripts = ids("GEMINI_ALLOWED_TRANSCRIPT_SESSION_IDS")
        policy = os.getenv("GEMINI_SOURCE_POLICY","approved").strip()
        if (not key or model not in FREE_MODELS or (fallback_model and fallback_model not in FREE_MODELS) or not re.fullmatch(r"[a-zA-Z0-9_.-]{3,80}",project)
                or policy not in {"approved","eligible"}
                or (policy=="approved" and (not classes or not (files or transcripts)))):
            raise ValueError("Incomplete Gemini Free Tier configuration")
        return cls(key,model,project,fallback_model,classes,files,transcripts,limit("GEMINI_RPM",12),
                   limit("GEMINI_TPM",200000),limit("GEMINI_RPD",400),os.getenv("GEMINI_QWEN_FALLBACK")=="1",policy)

    def permits(self, scope, row):
        if self.source_policy=="eligible":
            return row["source_type"] in {"document","transcript"}
        if str(scope["class_id"]) not in self.classes:
            return False
        if row["source_type"]=="document":
            return str(row["file_id"]) in self.files
        return (str(scope["session_id"]) in self.transcript_sessions
                and (row["file_id"] is None or str(row["file_id"]) in self.files))



APPROVED_SOURCE = """
    WITH candidate AS (
        SELECT lc.file_id,lc.session_id,lc.chunk_text AS content
        FROM lecture_chunks lc WHERE :kind='document' AND lc.chunk_id=:source
          AND lc.slide_id IS NULL AND lc.transcript_id IS NULL AND lc.class_id=:cid
        UNION ALL
        SELECT t.file_id,t.session_id,t.original_text
        FROM transcripts t JOIN sessions st ON st.session_id=t.session_id
        JOIN classes owner ON owner.class_id=st.class_id
        WHERE :kind='transcript' AND t.transcript_id=:source AND st.class_id=:cid
          AND t.source_type='STT' AND (st.status='ENDED' OR (
              st.status='LIVE' AND t.lecturer_id=owner.lecturer_id
              AND t.created_at<=statement_timestamp()-make_interval(secs=>:settle)))
          AND (t.file_id IS NOT NULL OR t.keyword_bound_file_id IS NULL)
    )
    SELECT EXISTS (
        SELECT 1 FROM candidate p JOIN classes c ON c.class_id=:cid AND c.status='ACTIVE'
        LEFT JOIN sessions s ON s.session_id=p.session_id AND s.class_id=c.class_id AND s.status<>'CANCELLED'
        LEFT JOIN lecture_files f ON f.file_id=p.file_id
        WHERE p.session_id IS NOT DISTINCT FROM CAST(:sid AS uuid)
          AND p.file_id IS NOT DISTINCT FROM CAST(:file AS uuid)
          AND (p.session_id IS NULL OR s.session_id IS NOT NULL)
          AND strpos(p.content,:passage)>0
          AND (:kind<>'document' OR keyword_document_candidate(f))
          AND (p.file_id IS NULL OR
               (f.visibility IN ('CLASS','PUBLIC') AND (f.class_id IS NULL OR f.class_id=c.class_id)
                AND (f.session_id=p.session_id OR (f.session_id IS NULL AND f.class_id=c.class_id))))
    )
"""


def current_source_is_approved(config, scope, row):
    if not config.permits(scope,row):
        return False
    result = db.session.execute(text(APPROVED_SOURCE),dict(
        cid=scope["class_id"],sid=scope["session_id"],file=row["file_id"],
        kind=row["source_type"],source=row["source_id"],passage=row["passage"],
        settle=TRANSCRIPT_SETTLE_SECONDS)).scalar_one()
    db.session.commit()
    return result


CONTEXT_SOURCES = """
    SELECT source_type,source_id,file_id,passage,context_session_id FROM (
        (SELECT 'document' AS source_type,lc.chunk_id AS source_id,f.file_id,left(lc.chunk_text,450) AS passage,lc.session_id AS context_session_id
         FROM lecture_chunks lc JOIN lecture_files f USING(file_id)
         WHERE (f.session_id=:sid OR (f.session_id IS NULL AND f.class_id=:cid))
           AND keyword_document_candidate(f)
           AND lc.slide_id IS NULL AND lc.transcript_id IS NULL AND length(lc.chunk_text)>80
         ORDER BY (f.session_id IS NOT NULL) DESC,length(lc.chunk_text) DESC,lc.chunk_id LIMIT 3)
        UNION ALL
        (SELECT 'transcript',t.transcript_id,t.file_id,left(t.original_text,450),t.session_id
         FROM transcripts t WHERE t.session_id=:sid AND :include_stt
           AND (:ended OR t.created_at<=statement_timestamp()-make_interval(secs=>:settle))
           AND t.source_type='STT' AND length(t.original_text)>80
         ORDER BY length(t.original_text) DESC,t.transcript_id LIMIT 3)
    ) AS candidates
"""


def lesson_context(config,scope):
    if not scope.get("session_id"):
        return {}
    rows=db.session.execute(text(CONTEXT_SOURCES),dict(
        sid=scope["session_id"],cid=scope["class_id"],ended=scope.get("status")=="ENDED",
        include_stt=scope.get("status") in {"LIVE","ENDED"},settle=TRANSCRIPT_SETTLE_SECONDS)).mappings().all()
    db.session.commit()
    context={}
    for row in rows:
        kind=row["source_type"]
        if kind in context:
            continue
        passage=screened_text(row["passage"],450)
        if passage and current_source_is_approved(config,dict(scope,session_id=row["context_session_id"]),row):
            context[kind]=passage
    return context


def retry_delay(error):
    headers = getattr(getattr(error,"response",None),"headers",{})
    value = headers.get("retry-after","") if headers else ""
    try:
        delay = int(value)
    except (TypeError,ValueError):
        delay = 60
    return max(60,min(delay,86400))


class GeminiLearning:
    def __init__(self, config):
        self.config = config

    @cached_property
    def client(self):
        from google import genai
        from google.genai.types import HttpOptions, HttpRetryOptions
        return genai.Client(api_key=self.config.key,vertexai=False,http_options=HttpOptions(
            base_url="https://generativelanguage.googleapis.com",api_version="v1beta",timeout=90000,
            retry_options=HttpRetryOptions(attempts=1)))

    def generate(self, feature, scope, source, system, schema, topic, max_output):
        return self._with_models(lambda model: self._generate(model,feature,scope,source,system,schema,topic,max_output))

    def _with_models(self, call):
        try:
            return call(self.config.model)
        except (GeminiDeferred,GeminiUnavailable) as error:
            fallback = self.config.fallback_model
            if (not fallback or fallback==self.config.model or str(error) not in {
                    "gemini_http_404","gemini_http_500","gemini_http_502","gemini_http_503",
                    "gemini_http_504","gemini_timeout","gemini_response_failed","gemini_retry_limit",
                    "gemini_model_overloaded"}):
                raise
            LOGGER.warning("Gemini primary failed (%s); trying configured Gemini model %s",error,fallback)
            return call(fallback)

    def _generate(self, model, feature, scope, source, system, schema, topic, max_output):
        if not current_source_is_approved(self.config,scope,source):
            raise GeminiUnavailable("gemini_source_disallowed")
        passage = screened_text(source["passage"],1200)
        if len(passage)<8:
            raise GeminiUnavailable("gemini_source_screened")
        # Only the approved passage and screened academic context leave the server.
        safe_topic = screened_text(topic,500)
        schema = screened_schema(schema["schema"])
        body = {"topic":safe_topic,"passage":passage}
        return self._request(model,feature,scope,system,schema,body,max_output)

    def _request(self, model, feature, scope, system, schema, data, max_output, *, validate=None):
        from google.genai.types import GenerateContentConfig, ThinkingConfig
        from httpx2 import TimeoutException

        body = json.dumps(data,ensure_ascii=False,sort_keys=True)
        def cache_key(requested_model):
            parts = [requested_model,feature,str(scope["session_id"]),system,schema,body,max_output]
            if "cache_scope" in scope:
                parts.append(scope["cache_scope"])
            return json.dumps(parts,ensure_ascii=False,sort_keys=True).encode()

        cache_material = cache_key(model)
        digest = hashlib.sha256(cache_material).hexdigest()
        secondary = self.config.fallback_model
        if model==self.config.model and secondary and secondary!=model:
            alternate_digest = hashlib.sha256(cache_key(secondary)).hexdigest()
            cached = cached_response(self.config,feature,scope,digest,alternate_digest)
            if cached is not None:
                return cached
        # UTF-8 bytes plus a framing allowance is conservative for these bounded text prompts.
        estimate = len(cache_material)+1024
        if estimate>self.config.tpm:
            raise GeminiUnavailable("gemini_prompt_budget")
        request_id,cached = reserve(self.config,model,feature,scope,digest,estimate)
        if request_id is None:
            return cached
        usage = {}
        try:
            result = self.client.models.generate_content(
                model=model,contents=body,config=GenerateContentConfig(
                    system_instruction=system,response_mime_type="application/json",response_json_schema=schema,
                    max_output_tokens=max_output,temperature=0.2,thinking_config=ThinkingConfig(thinking_level="minimal")))
            metadata = result.usage_metadata
            if metadata is not None:
                usage = dict(input=metadata.prompt_token_count,output=metadata.candidates_token_count,
                             thinking=metadata.thoughts_token_count,total=metadata.total_token_count)
            payload = json.loads(result.text or "")
            if not isinstance(payload,dict) or len(result.text or "")>120000:
                raise ValueError("Invalid response")
            if validate:
                validate(payload)
        except (TimeoutError, TimeoutException):
            record_result(request_id,usage=usage,error="gemini_timeout")
            raise GeminiUnavailable("gemini_timeout") from None
        except Exception as error:
            if getattr(error,"code",None)==429:
                retry_at = datetime.now(timezone.utc)+timedelta(seconds=retry_delay(error))
                record_result(request_id,usage=usage,error="gemini_rate_limit",retry_at=retry_at)
                raise GeminiDeferred(retry_at,"gemini_rate_limit") from None
            # Avoid provider exceptions that may include prompts or request headers.
            code = getattr(error,"code",None)
            code = f"gemini_http_{code}" if isinstance(code,int) else "gemini_response_failed"
            retry_at = datetime.now(timezone.utc)+timedelta(seconds=retry_delay(error)) if code=="gemini_http_503" else None
            record_result(request_id,usage=usage,error=code,retry_at=retry_at)
            raise GeminiUnavailable(code) from None
        record_result(request_id,payload=payload,usage=usage)
        return payload

    def _batch(self, feature, scope, rows, system, output_schema, topic, max_output):
        passages = []
        indexes = {}
        chosen = []
        for row in rows:
            if not current_source_is_approved(self.config,scope,row):
                LOGGER.warning("Gemini skipped a source whose export permission is no longer valid")
                continue
            passage = screened_text(row["passage"],1200)
            if len(passage)<8:
                LOGGER.info("Gemini skipped a source excluded by content screening")
                continue
            if passage not in indexes:
                indexes[passage] = len(passages)
                passages.append(passage)
            chosen.append((row,indexes[passage]))
        if not passages:
            return []
        schema = {
            "type":"object","required":["results"],"additionalProperties":False,
            "properties":{"results":{"type":"array","minItems":len(passages),"maxItems":len(passages),
                "items":{"type":"object","required":["index","result"],"additionalProperties":False,
                    "properties":{"index":{"type":"integer"},"result":screened_schema(output_schema["schema"])}}}},
        }
        batch_system = system + (
            "\nHandle each passage independently. Return an entry in results for every zero-based index, "
            "with its normal response in result. Never use evidence from one passage in another entry."
        )
        body = {"topic":screened_text(topic,500),"passages":passages}
        def validate(payload):
            values = payload.get("results")
            if (not isinstance(values,list) or len(values)!=len(passages)
                    or any(not isinstance(item,dict) or type(item.get("index")) is not int
                           or not isinstance(item.get("result"),dict) for item in values)):
                raise ValueError("Malformed Gemini batch")
            if {item["index"] for item in values}!=set(range(len(passages))):
                raise ValueError("Gemini batch has missing or duplicate indexes")

        source_kinds = {row.get("source_type") for row,index in chosen}
        supporting_kinds = {"document","transcript"} if len(source_kinds)==2 else (
            {"transcript"} if "document" in source_kinds else {"document"})
        context = {kind: value for kind,value in lesson_context(self.config,scope).items()
                   if kind in supporting_kinds}
        if context:
            body["lesson_context"] = context
            batch_system += (" Use lesson_context only to clarify terminology or speaker references. "
                             "It is not evidence for the output; cite only the indexed passage.")
        try:
            payload = self._with_models(lambda model:self._request(
                model,feature,scope,batch_system,schema,body,max_output * len(passages),validate=validate,
            ))
        except GeminiUnavailable as error:
            if str(error)!="gemini_response_failed" or len(rows)<2:
                raise
            middle=len(rows)//2
            return self._batch(feature,scope,rows[:middle],system,output_schema,topic,max_output) + self._batch(
                feature,scope,rows[middle:],system,output_schema,topic,max_output,
            )
        by_index = {item["index"]:item["result"] for item in payload["results"]}
        return [(row,by_index[index]) for row,index in chosen]

    def vocabulary(self, scope, rows, topic):
        from keyword_language_models import SYSTEM, VOCABULARY_SCHEMA, validated_terms

        prompt = SYSTEM.replace("Extract up to two","Extract all important").replace(
            "If there is only one clear specialist term, return one.", "Choose the number of terms based on the subject matter."
        ) + (" Use the course title as the primary subject when present. Identify multiword expressions and "
             "acronyms as complete terms. If the acronym and its expansion both appear, use the established "
             "English expansion as term_en and record the explicitly attested form as surface_form. "
             "Reject names of projects or organizations and phrases that are only topical, but preserve ordinary "
             "words when the passage uses them in a precise technical sense. Translate to the established "
             "Vietnamese term for that sense, rather than translating each word in isolation.")
        batch = self._batch("vocabulary",scope,rows,prompt,VOCABULARY_SCHEMA,topic,1900)
        return [((row["source_id"],row["part"]),[
            term for term in validated_terms(payload,row["passage"],limit=None)
            if term["vi"] and "[redacted]" not in term["quote"]
        ]) for row,payload in batch]

    def notebook(self, scope, rows, topic):
        from learning_notebook_worker import GEMINI_NOTEBOOK_SYSTEM, NOTEBOOK_SCHEMA, verified_section

        batch = self._batch("notebook",scope,rows,GEMINI_NOTEBOOK_SYSTEM,NOTEBOOK_SCHEMA,topic,2600)
        return [((row["source_id"],row["part"]),verified_section(payload,row["passage"],uncapped=True))
                for row,payload in batch]


def provider_pending(gemini, query, scope):
    """Select approved sources before pagination, not just from the first batch."""
    if gemini is None or gemini.config.source_policy=="eligible":
        return query, {}
    clause = """ AND (
        (p.source_type='document' AND p.file_id::text=ANY(:approved_files))
        OR (p.source_type='transcript' AND :approve_transcript
            AND (p.file_id IS NULL OR p.file_id::text=ANY(:approved_files)))
    )"""
    allowed = str(scope["class_id"]) in gemini.config.classes
    return query.replace("WHERE done.source_id IS NULL","WHERE done.source_id IS NULL"+clause), {
        "approved_files":list(gemini.config.files) if allowed else [],
        "approve_transcript":allowed and str(scope["session_id"]) in gemini.config.transcript_sessions,
    }


def select_inference(provider, cloud, local):
    if provider is None:
        return local()
    try:
        return cloud()
    except (GeminiDeferred,GeminiUnavailable) as error:
        if not provider.config.fallback:
            raise
        LOGGER.warning("Gemini %s; using explicitly configured Qwen fallback",str(error))
        return local()
