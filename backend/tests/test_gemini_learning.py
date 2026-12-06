from types import SimpleNamespace
from uuid import uuid4

import pytest

from gemini_learning import GeminiConfig, GeminiLearning, screened_text, select_inference
from gemini_learning_quota import GeminiDeferred, GeminiUnavailable


def test_free_tier_configuration_has_no_default_model_and_hard_caps(monkeypatch):
    class_id,file_id,session_id=map(str,(uuid4(),uuid4(),uuid4()))
    for key,value in {
        "GEMINI_API_KEY":"test-key", "GEMINI_MODEL":"gemini-3.5-flash-lite",
        "GEMINI_PROJECT_SCOPE":"test-project", "GEMINI_ALLOWED_CLASS_IDS":class_id,
        "GEMINI_ALLOWED_FILE_IDS":file_id, "GEMINI_ALLOWED_TRANSCRIPT_SESSION_IDS":session_id,
        "GEMINI_RPM":"15","GEMINI_TPM":"250000","GEMINI_RPD":"500",
    }.items():
        monkeypatch.setenv(key,value)
    monkeypatch.delenv("GEMINI_SOURCE_POLICY",raising=False)
    monkeypatch.delenv("GEMINI_FREE_TIER_CONFIRMED",raising=False)
    assert GeminiConfig.from_environment() is None
    monkeypatch.setenv("GEMINI_FREE_TIER_CONFIRMED","1")
    options=GeminiConfig.from_environment()
    assert (options.rpm,options.tpm,options.rpd)==(12,200000,400)
    scope=dict(class_id=class_id,session_id=session_id)
    assert options.permits(scope,dict(source_type="document",file_id=file_id))
    assert not options.permits(dict(scope,class_id=uuid4()),dict(source_type="document",file_id=file_id))
    assert not options.permits(scope,dict(source_type="document",file_id=uuid4()))
    assert options.permits(scope,dict(source_type="transcript",file_id=None))
    assert not options.permits(scope,dict(source_type="transcript",file_id=uuid4()))
    monkeypatch.setenv("GEMINI_MODEL","gemini-3.5-flash")
    with pytest.raises(ValueError):
        GeminiConfig.from_environment()


def test_local_privacy_filter_redacts_common_contact_data_and_rejects_private_documents():
    assert screened_text("Curriculum vitae",1200)==""
    data="VPN tunneling. Contact: test@example.test https://example.test/secret +84 123 456 789"
    cleaned=screened_text(data,1200)
    assert cleaned.startswith("VPN tunneling.")
    assert cleaned.count("[redacted]")==3
    assert screened_text("a"*1201,1200)==""


def test_provider_fallback_does_not_switch_gemini_model_on_quota(monkeypatch):
    provider=GeminiLearning(SimpleNamespace(model="primary",fallback_model="secondary"))
    calls=[]
    def infer(model,*args):
        calls.append(model)
        if model=="primary":
            raise GeminiUnavailable("gemini_http_503")
        return {"ok":True}
    monkeypatch.setattr(provider,"_generate",infer)
    assert provider.generate("notebook",{},{},"",{},"",100)=={"ok":True}
    assert calls==["primary","secondary"]

    def rate_limited(model,*args):
        assert model=="primary"
        raise GeminiDeferred(None,"gemini_rate_limit")
    monkeypatch.setattr(provider,"_generate",rate_limited)
    with pytest.raises(GeminiDeferred):
        provider.generate("notebook",{},{},"",{},"",100)


def test_gemini_error_does_not_silently_switch_to_local():
    provider = SimpleNamespace(config=SimpleNamespace(fallback=False))
    def quota():
        raise GeminiDeferred(None,"gemini_rate_limit")
    with pytest.raises(GeminiDeferred):
        select_inference(provider,quota,lambda: pytest.fail("Qwen fallback was not enabled"))
    provider.config.fallback = True
    assert select_inference(provider,quota,lambda:"local")=="local"


def test_batch_requests_only_approved_text_once_and_keeps_source_ids(monkeypatch):
    provider = GeminiLearning(SimpleNamespace(model="primary",fallback_model=""))
    def approved(config,scope,row):
        return row["source_id"] != "excluded"
    def request(model,feature,scope,system,schema,body,max_output,validate):
        assert body["passages"]==["A database index speeds up lookup."]
        payload = {"results":[{"index":0,"result":{"terms":[]}}]}
        with pytest.raises(ValueError):
            validate({"results":[{"index":1,"result":{}}]})
        validate(payload)
        return payload
    monkeypatch.setattr("gemini_learning.current_source_is_approved",approved)
    monkeypatch.setattr(provider,"_request",request)
    rows = [dict(source_id=key,part=1,passage="A database index speeds up lookup.")
            for key in ("one","two","excluded")]
    assert provider.vocabulary({},rows,"Databases")==[(("one",1),[]),(("two",1),[])]


def test_eligible_policy_requires_opt_in_and_still_checks_current_sources(monkeypatch):
    from gemini_learning import current_source_is_approved

    for name in ("GEMINI_ALLOWED_CLASS_IDS", "GEMINI_ALLOWED_FILE_IDS",
                 "GEMINI_ALLOWED_TRANSCRIPT_SESSION_IDS", "GEMINI_FALLBACK_MODEL",
                 "GEMINI_SOURCE_POLICY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in {
        "GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "gemini-3.5-flash-lite",
        "GEMINI_PROJECT_SCOPE": "test-project", "GEMINI_FREE_TIER_CONFIRMED": "1",
    }.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        GeminiConfig.from_environment()
    monkeypatch.setenv("GEMINI_SOURCE_POLICY", "eligible")
    config = GeminiConfig.from_environment()
    class_id, session_id, source_id = (uuid4() for _ in range(3))
    scope = dict(class_id=class_id, session_id=session_id)
    def lookup(query, params):
        assert "st.status='ENDED'" in str(query)
        assert params["cid"] == class_id and params["source"] == source_id
        return SimpleNamespace(scalar_one=lambda: False)
    session = SimpleNamespace(execute=lookup, commit=lambda: None)
    monkeypatch.setattr("gemini_learning.db", SimpleNamespace(session=session))
    row = dict(source_type="transcript", source_id=source_id, file_id=None, passage="A recorded transcript.")
    assert config.permits(scope, row)
    assert not current_source_is_approved(config, scope, row)


def test_gemini_retains_all_grounded_terms(monkeypatch):
    provider = GeminiLearning(SimpleNamespace())
    words = ["Hash Index", "Primary Key", "Query Plan", "Isolation Level", "Join Operator"]
    passage = " and ".join(words)
    terms = [dict(term_en=word, surface_form=word, quotation=passage,
                  meaning_en=word, meaning_vi="Thuat ngu", definition_en="A definition",
                  explanation_vi="Giai thich", example_vi="Vi du") for word in words]
    terms.append(dict(terms[0], quotation="A fabricated source"))
    monkeypatch.setattr(provider, "_batch", lambda *args: [(dict(source_id="page", part=1, passage=passage),
                                                           dict(terms=terms))])
    result = provider.vocabulary({}, [], "Databases")
    assert [value["en"] for value in result[0][1]] == words


def test_gemini_retains_subsections_and_procedure_steps():
    from learning_notebook_worker import verified_section

    passage = "An original source about transaction isolation and locking."
    subsections = [dict(titleVi=f"Muc {n}", titleEn=f"Section {n}",
                        items=[dict(kind="procedure", vi=f"Quy trinh {n}", en=f"Procedure {n}",
                                    support=[dict(vi=f"Buoc {n}-{i}", en=f"Step {n}-{i}") for i in range(4)])])
                   for n in range(4)]
    payload = dict(titleVi="Co so du lieu", titleEn="Database", quote=passage, subsections=subsections)
    assert len(verified_section(payload, passage)[0]["subsections"]) == 2
    section, quote = verified_section(payload, passage, uncapped=True)
    assert quote == passage and len(section["subsections"]) == 4
    assert len(section["subsections"][3]["items"][0]["support"]) == 4
    assert verified_section(dict(payload, quote="Invented evidence"), passage, uncapped=True) is None


def test_cached_gemini_fallback_does_not_reserve_another_primary_call(monkeypatch):
    pytest.importorskip("google.genai")
    config = SimpleNamespace(model="primary", fallback_model="secondary")
    provider = GeminiLearning(config)
    cached = {"results": []}
    monkeypatch.setattr("gemini_learning.cached_response", lambda *args: cached)
    monkeypatch.setattr("gemini_learning.reserve", lambda *args: pytest.fail("Quota was reserved again"))
    assert provider._request("primary", "notebook", dict(session_id=uuid4()), "", {}, {}, 100) == cached


def test_real_sdk_timeout_type_is_recorded_without_resplitting(monkeypatch):
    pytest.importorskip("google.genai")
    from httpx2 import ReadTimeout
    provider = GeminiLearning(SimpleNamespace(model="primary", fallback_model="", tpm=200000))
    failures = []
    def timeout(**kwargs):
        raise ReadTimeout("provider details must not escape")
    provider.client = SimpleNamespace(models=SimpleNamespace(generate_content=timeout))
    monkeypatch.setattr("gemini_learning.reserve", lambda *args: ("request", None))
    monkeypatch.setattr("gemini_learning.record_result", lambda identifier, **data: failures.append((identifier, data)))
    with pytest.raises(GeminiUnavailable, match="^gemini_timeout$"):
        provider._request("primary", "notebook", dict(session_id=uuid4()), "", {}, {}, 100)
    assert failures == [("request", {"usage": {}, "error": "gemini_timeout"})]


def test_existing_primary_cache_has_precedence_over_secondary(monkeypatch):
    from gemini_learning_quota import cached_response

    value = {"results": [{"index": 0}]}
    def query(statement, params):
        assert "ORDER BY (input_hash=:primary) DESC" in str(statement)
        assert params["primary"] == "preferred" and params["alternate"] == "secondary"
        return SimpleNamespace(scalar=lambda: value)
    session = SimpleNamespace(execute=query, commit=lambda: None)
    monkeypatch.setattr("gemini_learning_quota.db", SimpleNamespace(session=session))
    assert cached_response(SimpleNamespace(project="project"), "notebook", dict(class_id=uuid4()),
                           "preferred", "secondary") == value



def test_gemini_503_records_a_cooldown_before_using_the_secondary_model(monkeypatch):
    pytest.importorskip("google.genai")
    from datetime import datetime, timezone

    provider = GeminiLearning(SimpleNamespace(model="primary", fallback_model="secondary", tpm=200000))
    reservations = []
    failures = []

    def claim(config, model, *args):
        reservations.append(model)
        if reservations == ["primary", "secondary", "primary"]:
            raise GeminiDeferred(failures[0]["retry_at"], "gemini_model_overloaded")
        return model, None

    def generate(*, model, **kwargs):
        if model == "primary":
            error = RuntimeError("sensitive provider message")
            error.code = 503
            raise error
        return SimpleNamespace(text='{"results":[]}', usage_metadata=None)

    provider.client = SimpleNamespace(models=SimpleNamespace(generate_content=generate))
    monkeypatch.setattr("gemini_learning.cached_response", lambda *args: None)
    monkeypatch.setattr("gemini_learning.reserve", claim)
    monkeypatch.setattr("gemini_learning.record_result",
                        lambda identifier, **fields: failures.append(fields) if "error" in fields else None)

    def invoke():
        return provider._with_models(lambda model: provider._request(
            model, "notebook", dict(session_id=uuid4()), "", {}, {}, 100))

    assert invoke() == {"results": []}
    assert invoke() == {"results": []}
    assert reservations == ["primary", "secondary", "primary", "secondary"]
    assert len(failures) == 1 and failures[0]["error"] == "gemini_http_503"
    assert 55 <= (failures[0]["retry_at"] - datetime.now(timezone.utc)).total_seconds() <= 60


def test_gemini_model_cooldown_defers_without_reserving_a_request(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from gemini_learning_quota import reserve

    now = datetime.now(timezone.utc)
    retry_at = now + timedelta(seconds=45)

    def execute(statement, params=None):
        sql = str(statement)
        if "pg_advisory_xact_lock" in sql:
            return None
        if "WITH local_time" in sql:
            return SimpleNamespace(one=lambda: (now, now-timedelta(hours=1), now+timedelta(hours=23)))
        if "SELECT state,response" in sql:
            return SimpleNamespace(mappings=lambda: SimpleNamespace(all=lambda: []))
        if "model_cooldown" in sql:
            assert "model=:model AND error_code='gemini_http_503'" in sql
            assert params["model"] == "primary"
            return SimpleNamespace(mappings=lambda: SimpleNamespace(one=lambda: dict(
                daily=5, minute=0, tokens=0, cooldown=None, model_cooldown=retry_at)))
        pytest.fail("No API request should be reserved while its model is paused")

    monkeypatch.setattr("gemini_learning_quota.db", SimpleNamespace(
        session=SimpleNamespace(execute=execute, commit=lambda: None)))
    config = SimpleNamespace(project="test", rpd=400, rpm=12, tpm=200000)
    with pytest.raises(GeminiDeferred, match="^gemini_model_overloaded$") as error:
        reserve(config, "primary", "vocabulary", dict(class_id=uuid4(), session_id=uuid4()), "hash", 50)
    assert error.value.until == retry_at
