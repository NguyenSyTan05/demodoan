import pytest
from learning_notebook_worker import verified_section

PASSAGE = "The congestion window limits outstanding data before an acknowledgment."
POINT = {"kind": "definition", "vi": "Gioi han du lieu dang gui", "en": "Limit for outstanding data",
         "support": [{"vi": "Dua vao xac nhan", "en": "Based on acknowledgments"}]}


def payload(quote=PASSAGE):
    return {"titleVi": "Kiem soat tac nghen", "titleEn": "Congestion control", "quote": quote,
            "subsections": [{"titleVi": "Cua so", "titleEn": "Window", "items": [POINT]}]}


def test_keeps_structured_bilingual_notes_with_an_exact_quote():
    section, quote = verified_section(payload(), PASSAGE)
    assert quote == PASSAGE
    assert section["subsections"][0]["items"][0] == POINT


def test_skips_unverified_material_and_rejects_a_malformed_model_response():
    assert verified_section(payload("Invented quotation"), PASSAGE) is None
    assert verified_section({"subsections": []}, PASSAGE) is None
    with pytest.raises(ValueError):
        verified_section({}, PASSAGE)


def test_repeated_points_are_removed_across_headings_and_languages():
    result = payload()
    result["subsections"].append({"titleVi":"Muc trung","titleEn":"Duplicate topic","items":[
        dict(POINT, vi="Muc viet khac", en="LIMIT for outstanding data."),
        dict(POINT, vi="Tinh toan cua so", en="Window calculation", support=[
            dict(vi="Dua vao xac nhan", en="Based on acknowledgments"),
            dict(vi="Vi du 1", en="Example 1"),
        ]),
    ]})
    section, quote = verified_section(result, PASSAGE)
    assert quote == PASSAGE
    assert len(section["subsections"]) == 2
    assert [item["en"] for item in section["subsections"][1]["items"]] == ["Window calculation"]
    assert section["subsections"][1]["items"][0]["support"] == [{"vi":"Vi du 1","en":"Example 1"}]
