"""Reserve project-wide Gemini quota before making any inference request."""
import json
from datetime import timedelta

from sqlalchemy import text
from extensions import db


class GeminiDeferred(Exception):
    def __init__(self, until, code):
        super().__init__(code)
        self.until = until
        self.code = code


class GeminiUnavailable(Exception):
    pass


def cached_response(config, feature, scope, primary_digest, alternate_digest):
    response = db.session.execute(text("""
        SELECT response FROM gemini_learning_requests
        WHERE project_scope=:project AND class_id IS NOT DISTINCT FROM CAST(:cid AS uuid) AND feature=:feature
          AND input_hash IN (:primary, :alternate) AND state='complete'
        ORDER BY (input_hash=:primary) DESC, started_at DESC LIMIT 1
    """), dict(project=config.project,cid=scope["class_id"],feature=feature,
               primary=primary_digest,alternate=alternate_digest)).scalar()
    db.session.commit()
    return response


def reserve(config, model, feature, scope, digest, estimate):
    params = dict(project=config.project,model=model,feature=feature,
                  cid=scope["class_id"],sid=scope["session_id"],digest=digest,estimate=estimate)
    # This lock lives only for the reservation transaction, never across a network call.
    db.session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:project, 4089))"),params)
    now, day_start, tomorrow = db.session.execute(text("""
        WITH local_time AS (SELECT clock_timestamp() AS now_at,
            date_trunc('day',clock_timestamp() AT TIME ZONE 'America/Los_Angeles') AS midnight)
        SELECT now_at,midnight AT TIME ZONE 'America/Los_Angeles',
            (midnight+interval '1 day') AT TIME ZONE 'America/Los_Angeles' FROM local_time
    """)).one()
    params.update(now=now,today=day_start)
    attempts = db.session.execute(text("""
        SELECT state,response,started_at,error_code,retry_at FROM gemini_learning_requests
        WHERE project_scope=:project AND class_id IS NOT DISTINCT FROM CAST(:cid AS uuid)
          AND feature=:feature AND input_hash=:digest
        ORDER BY started_at DESC LIMIT 6
    """),params).mappings().all()
    for previous in attempts:
        if previous["state"]=="complete":
            db.session.commit()
            return None,previous["response"]
    if attempts and attempts[0]["state"]=="calling":
        lease = attempts[0]["started_at"]+timedelta(minutes=4)
        if lease>now:
            db.session.commit()
            raise GeminiDeferred(lease,"gemini_in_flight")
    if sum(a["started_at"]>=day_start for a in attempts)>=3:
        db.session.commit()
        raise GeminiUnavailable("gemini_retry_limit")
    quota = db.session.execute(text("""
        SELECT count(*) FILTER (WHERE started_at>=:today) AS daily,
               count(*) FILTER (WHERE started_at>CAST(:now AS timestamptz)-interval '60 seconds') AS minute,
               coalesce(sum(coalesce(input_tokens,reserved_input))
                   FILTER (WHERE started_at>CAST(:now AS timestamptz)-interval '60 seconds'),0) AS tokens,
               max(retry_at) FILTER (WHERE error_code='gemini_rate_limit') AS cooldown,
               max(retry_at) FILTER (WHERE model=:model AND error_code='gemini_http_503') AS model_cooldown
        FROM gemini_learning_requests
        WHERE project_scope=:project AND (started_at>=least(
            CAST(:today AS timestamptz),CAST(:now AS timestamptz)-interval '60 seconds')
            OR (error_code IN ('gemini_rate_limit','gemini_http_503') AND retry_at>CAST(:now AS timestamptz)))
    """),params).mappings().one()
    if quota["daily"]>=config.rpd:
        db.session.commit()
        raise GeminiDeferred(tomorrow,"gemini_daily_quota")
    if quota["cooldown"] and quota["cooldown"]>now:
        db.session.commit()
        raise GeminiDeferred(quota["cooldown"],"gemini_rate_limit")
    if quota["model_cooldown"] and quota["model_cooldown"]>now:
        db.session.commit()
        raise GeminiDeferred(quota["model_cooldown"],"gemini_model_overloaded")
    if quota["minute"]>=config.rpm or quota["tokens"]+estimate>config.tpm:
        db.session.commit()
        raise GeminiDeferred(now+timedelta(seconds=60),"gemini_minute_quota")
    request_id = db.session.execute(text("""
        INSERT INTO gemini_learning_requests(project_scope,model,feature,class_id,session_id,input_hash,reserved_input)
        VALUES (:project,:model,:feature,:cid,:sid,:digest,:estimate) RETURNING request_id
    """), params).scalar_one()
    db.session.commit()
    return request_id,None


def record_result(request_id, payload=None, usage=None, error=None, retry_at=None):
    usage = usage or {}
    db.session.execute(text("""
        UPDATE gemini_learning_requests SET state=:state,response=CAST(:payload AS jsonb),error_code=:error,
            retry_at=:retry_at,input_tokens=:input,output_tokens=:output,thinking_tokens=:thinking,total_tokens=:total
        WHERE request_id=:request_id AND state='calling'
    """),dict(request_id=request_id,state="complete" if payload is not None else "failed",
              payload=json.dumps(payload,ensure_ascii=False) if payload is not None else None,error=error,retry_at=retry_at,
              input=usage.get("input"),output=usage.get("output"),thinking=usage.get("thinking"),total=usage.get("total")))
    db.session.commit()
