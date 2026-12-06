import pytest
from notebook_editions import clean_edition, clean_html, visible_edition

SOURCE = "62c4982a-d95c-410b-ab57-004931087186"


def node(key="root", source=SOURCE, children=None):
    return dict(id=key,title=" Main ",html="<b>Definition</b>",kind="definition",
                sourceId=source,important=True,children=children or [])


def test_round_trip_and_live_source_redaction():
    payload = dict(sections=[node(children=[node("child")]),node("own",None)], acknowledged={SOURCE:"a"*64})
    clean = clean_edition(payload,{SOURCE})
    assert clean["sections"][0]["title"] == "Main"
    assert clean["sections"][0]["children"][0]["id"] == "child"
    assert [n["id"] for n in visible_edition(clean,set())["sections"]] == ["own"]
    with pytest.raises(ValueError):
        clean_edition(payload,set())


def test_validation_rejects_duplicate_keys_and_excess_depth():
    with pytest.raises(ValueError):
        clean_edition(dict(sections=[node(),node()],acknowledged={}),{SOURCE})
    with pytest.raises(ValueError):
        clean_edition(dict(sections=[node(children=[node("middle",children=[node("deep")])])],
                           acknowledged={}),{SOURCE})


def test_html_preserves_editing_features_and_removes_unsafe_markup():
    result = clean_html('''<img src="https://example.com/a" onerror="boom()"><a href="javascript:alert(1)">x</a>
        <span style="color:#123;background-image:url(x)" data-formula="true">x²</span>
        <span style="font-weight:700;font-style:italic;text-decoration-line:underline">format</span>
        <code data-formula="true">x + y</code>
        <a href="https://example.com/">ok</a><table><tr><td><i>cell</i></td></tr></table>''')
    assert "onerror" not in result and "javascript" not in result and "background-image" not in result
    assert '<span style="color:#123" data-formula="true">x²</span>' in result
    assert 'rel="noopener noreferrer"' in result
    assert '<code data-formula="true">x + y</code>' in result
    assert "font-weight:700;font-style:italic;text-decoration-line:underline" in result
    assert "<table><tr><td><i>cell</i></td></tr></table>" in result


def test_large_edition_preserves_all_headings():
    sections = [node(f"heading-{i}",None) for i in range(850)]
    sections[0]["children"] = [node(f"subheading-{i}",None) for i in range(110)]
    saved = clean_edition(dict(sections=sections,acknowledged={}),set())
    assert len(saved["sections"]) == 850
    assert len(saved["sections"][0]["children"]) == 110
