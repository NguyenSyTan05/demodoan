from io import BytesIO
from zipfile import ZipFile

import pytest

from keyword_document_index import read_document
from lecture_file_text import passages


def deck(relation):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("ppt/presentation.xml", """
            <presentation xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
                <sldIdLst><sldId id="2" r:id="r2"/><sldId id="1" r:id="r1"/></sldIdLst>
            </presentation>""")
        archive.writestr("ppt/_rels/presentation.xml.rels", f"""
            <Relationships>
                <Relationship Id="r1" Type="type/slide" Target="slides/slide1.xml"/>
                {relation}
            </Relationships>""")
        archive.writestr("ppt/slides/slide1.xml", "<slide><p>Second topic</p></slide>")
        archive.writestr("ppt/slides/slide2.xml", "<slide><p>First topic</p></slide>")
    return buffer.getvalue()


def test_learning_uses_source_slide_order_without_changing_other_readers():
    data = deck('<Relationship Id="r2" Type="type/slide" Target="/ppt/slides/slide2.xml"/>')
    assert read_document(data,"pptx") == [(1,"First topic"),(2,"Second topic")]
    assert list(passages(data,"pptx")) == [(1,"Second topic"),(2,"First topic")]


def test_learning_never_follows_external_slide_relationships():
    data = deck('<Relationship Id="r2" Type="type/slide" TargetMode="External" Target="https://example.test/x"/>')
    with pytest.raises(ValueError,match="slide reference"):
        read_document(data,"pptx")
