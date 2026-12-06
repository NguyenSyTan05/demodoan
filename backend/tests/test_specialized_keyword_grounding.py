from types import SimpleNamespace

from keyword_language_models import AI_ROOT, KeywordModels, validated_terms


PASSAGE = "TCP uses a congestion window to limit the amount of unacknowledged data."
TERM = {
    "term_en": "Congestion window",
    "surface_form": "congestion window",
    "quotation": PASSAGE,
    "meaning_en": "Sender congestion limit",
    "meaning_vi": "Cua so tac nghen",
    "definition_en": "A sender-side limit on unacknowledged data.",
    "explanation_vi": "Gioi han luong du lieu chua duoc xac nhan.",
    "example_vi": "May gui giam cua so sau khi mat goi.",
}


def test_grounded_candidate_deduplicates_case_and_spacing():
    matches = validated_terms({"terms": [TERM, dict(TERM, term_en="CONGESTION  WINDOW")]}, PASSAGE)
    assert len(matches) == 1
    assert matches[0]["key"] == "congestion window"
    assert matches[0]["quote"] == PASSAGE


def test_does_not_accept_a_fabricated_quotation_or_unrelated_english_term():
    assert not validated_terms({"terms": [dict(TERM, quotation="TCP uses another window.")]}, PASSAGE)
    assert not validated_terms({"terms": [dict(TERM, term_en="Quantum circuit")]}, PASSAGE)


def test_ordinary_classroom_vocabulary_is_filtered_even_with_a_real_quote():
    quote = "This lesson is being recorded."
    raw = dict(TERM, term_en="Lesson", surface_form="lesson", quotation=quote)
    assert not validated_terms({"terms": [raw]}, quote)


def test_worker_requests_a_terms_array_and_still_verifies_evidence(monkeypatch):
    monkeypatch.syspath_prepend(str(AI_ROOT))
    models = object.__new__(KeywordModels)
    from core import llm_adapter

    model_calls = []

    def fake_chat_json(*args, json_schema=None, **kwargs):
        model_calls.append(json_schema)
        return {"terms": [TERM, dict(TERM, quotation="Invented evidence.")]}

    monkeypatch.setattr(llm_adapter, "chat_json", fake_chat_json)
    models.__dict__["translator"] = SimpleNamespace(transcript_text=lambda *_: "Congestion limit")
    terms = models.extract(("http://127.0.0.1", "qwen-test", "test"), "TCP", PASSAGE)

    frame = model_calls[0]["schema"]
    assert frame["required"] == ["terms"]
    assert frame["properties"]["terms"]["type"] == "array"
    assert len(terms) == 1
    assert terms[0]["quote"] == PASSAGE
