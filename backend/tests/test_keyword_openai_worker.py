import json
from keyword_openai_worker import FIELDS, OpenAIConfig, openai_configuration, request_explanation


def test_external_enrichment_is_opt_in(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("KEYWORD_OPENAI_MODEL", "configured-model")
    assert openai_configuration() is None


def test_external_payload_contains_only_term_and_gloss(monkeypatch):
    from keyword_language_models import AI_ROOT
    monkeypatch.syspath_prepend(str(AI_ROOT))
    from core import llm_adapter

    def completion(base, model, key, messages, **options):
        assert base == "https://api.openai.com/v1"
        assert json.loads(messages[1]["content"]) == {"term": "Dataset", "gloss": "Tap du lieu"}
        assert options["json_schema"]["strict"]
        assert options["max_completion_tokens"] == 1100
        return {field: field for field in FIELDS}

    monkeypatch.setattr(llm_adapter,"chat_json",completion)
    assert request_explanation(OpenAIConfig("test","test-key"),
        {"term_en":"Dataset","term_vi":"Tap du lieu","quotation":"must stay local"})["definitionEn"] == "definitionEn"
