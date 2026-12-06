from types import SimpleNamespace

import pytest

from gemini_keyword_explanations import approved_sources, signature, validate_explanation


def detail():
    return dict(
        meaningVi="Chỉ mục băm",
        definitionVi="Chỉ mục sử dụng hàm băm.",
        definitionEn="An index backed by a hash function.",
        explanationVi="Hàm băm ánh xạ khóa vào một nhóm, nhờ đó truy vấn bằng nhau không cần quét toàn bộ bảng.",
        explanationEn="The hash function maps a key into a bucket so that equality searches can avoid scanning the entire table.",
        exampleVi="Dùng mã khách hàng để tra cứu đúng bản ghi.",
        exampleEn="Use customer ID to find the matching record.",
        related=["Hash function","Hash function"],
    )


def item():
    return dict(classId="course-a",sessionId="lesson-a",courseName="Databases",className="DB",
                sessionTitle="Indexes",en="Hash index",vi="Chỉ mục băm",sources=[
                    dict(id="proof-1",kind="document",chunkId="page-1",fileId="book",
                         quote="Hash index finds matching keys.")],
                )


def test_keeps_parallel_sections_and_rejects_repeated_definition():
    output=validate_explanation(detail())
    assert output["definitionVi"]!=output["explanationVi"]
    assert output["related"]==["Hash function"]
    with pytest.raises(ValueError):
        validate_explanation(dict(detail(),explanationEn=detail()["definitionEn"]))
    with pytest.raises(ValueError):
        validate_explanation(dict(detail(),exampleVi=""))


def test_fingerprint_invalidates_changed_source_or_subject_without_proof_id_churn():
    original=item()
    replaced=dict(original,sources=[dict(original["sources"][0],id="proof-2")])
    changed=dict(original,sources=[dict(original["sources"][0],quote="New evidence.")])
    assert signature(original)==signature(replaced)
    assert signature(original)!=signature(changed)
    assert signature(original)!=signature(dict(original,courseName="Distributed systems"))
    assert signature(original)!=signature(dict(original,classId="other-class"))


def test_evidence_remains_scoped_and_private_text_is_excluded():
    original=item()
    original["sources"].append(dict(kind="transcript",transcriptId="stt",fileId=None,
                                    quote="Contact someone@example.test about the hash index."))
    config=SimpleNamespace(permits=lambda scope,source:scope["class_id"]=="course-a")
    scope, sources=approved_sources(original,config)
    assert scope["session_id"]=="lesson-a"
    assert len(sources)==1 and sources[0]["source_id"]=="page-1"
    assert approved_sources(dict(original,classId="other-class"),config)[1]==[]
