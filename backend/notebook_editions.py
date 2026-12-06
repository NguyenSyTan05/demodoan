"""Validated storage format for editable student lecture notebooks."""
import base64
import binascii
import re
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit
from uuid import UUID

TAGS = frozenset("p div br span b strong i em u mark ol ul li table tbody thead tr td th a img code pre blockquote h3 h4 font".split())
VOID = {"br", "img"}
COLOR = re.compile(r"#[0-9a-f]{3,8}|rgba?\([0-9.,% ]{3,32}\)|black|blue|red|green|yellow|transparent", re.I)
INLINE_STYLES = {
    "color": COLOR, "background-color": COLOR,
    "font-weight": re.compile(r"normal|bold|[1-9]00", re.I),
    "font-style": re.compile(r"normal|italic", re.I),
    "text-decoration": re.compile(r"none|underline", re.I),
    "text-decoration-line": re.compile(r"none|underline", re.I),
}
IMAGE = re.compile(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)")
NODE_ID = re.compile(r"[a-zA-Z0-9_-]{1,96}")
KINDS = {"point", "definition", "formula", "example", "remember", "procedure", "personal"}


def safe_image(value):
    match = IMAGE.fullmatch(value)
    if not match or len(value) > 183000:
        return False
    try:
        content = base64.b64decode(match[2], validate=True)
    except binascii.Error:
        return False
    signatures = {"png": b"\x89PNG\r\n\x1a\n", "jpeg": b"\xff\xd8\xff", "webp": b"RIFF"}
    return content.startswith(signatures[match[1]]) and (match[1] != "webp" or content[8:12] == b"WEBP")


class NotebookMarkup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag not in TAGS or len(self.stack) >= 40:
            return
        cleaned = {}
        for attr, value in attrs:
            if not isinstance(value, str):
                continue
            if tag == "img" and ((attr == "src" and safe_image(value)) or (attr == "alt" and len(value) <= 200)):
                cleaned[attr] = value
            if tag == "a" and attr == "href" and len(value) <= 2048 and not re.search(r"[\s\x00-\x1f]", value):
                try:
                    target = urlsplit(value)
                    if (target.scheme in {"https", "http"} and target.hostname) or (target.scheme == "mailto" and "@" in target.path):
                        cleaned[attr] = value
                except ValueError:
                    pass
            if attr == "style":
                rules = []
                for rule in value.split(";"):
                    name, _, styling = rule.partition(":")
                    name, styling = name.strip().lower(), styling.strip()
                    pattern = INLINE_STYLES.get(name)
                    if pattern and pattern.fullmatch(styling):
                        rules.append(f"{name}:{styling}")
                if rules:
                    cleaned[attr] = ";".join(rules)
            if tag == "font" and attr == "color" and COLOR.fullmatch(value):
                cleaned[attr] = value
        if tag == "img" and "src" not in cleaned:
            return
        if tag == "a" and "href" in cleaned:
            cleaned.update(target="_blank", rel="noopener noreferrer")
        if tag == "blockquote":
            note_kind = dict(attrs).get("data-note-kind")
            if note_kind in KINDS:
                cleaned["data-note-kind"] = note_kind
        if tag in {"span", "code"} and ("data-formula", "true") in attrs:
            cleaned["data-formula"] = "true"
        props = "".join(f' {key}="{escape(value, quote=True)}"' for key, value in cleaned.items())
        self.out.append(f"<{tag}{props}>")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack:
                current = self.stack.pop()
                self.out.append(f"</{current}>")
                if current == tag:
                    break

    def handle_data(self, data):
        self.out.append(escape(data))

    def result(self):
        self.close()
        return "".join(self.out) + "".join(f"</{tag}>" for tag in reversed(self.stack))


def clean_html(value):
    parser = NotebookMarkup()
    parser.feed(value)
    return parser.result()


def clean_edition(data, visible_sources):
    if not isinstance(data, dict):
        raise ValueError("Expected object")
    sections = data.get("sections")
    acknowledged = data.get("acknowledged")
    if not isinstance(sections, list) or not isinstance(acknowledged, dict):
        raise ValueError("Invalid edition")
    for source, fingerprint in acknowledged.items():
        if str(UUID(source)) != source or not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}",fingerprint):
            raise ValueError("Invalid source fingerprint")
    seen = set()
    size = 0

    def clean_nodes(nodes, nested=False):
        nonlocal size
        if not isinstance(nodes,list):
            raise ValueError("Invalid notebook tree")
        result = []
        for node in nodes:
            if not isinstance(node,dict):
                raise ValueError("Invalid section")
            key, title, body = (node.get(field) for field in ("id","title","html"))
            source, kind, important = (node.get(field) for field in ("sourceId","kind","important"))
            if (not isinstance(key,str) or not NODE_ID.fullmatch(key) or key in seen
                    or not isinstance(title,str) or not 1<=len(title.strip())<=180 or "\x00" in title
                    or not isinstance(body,str) or "\x00" in body or not isinstance(kind,str) or kind not in KINDS
                    or not isinstance(important,bool)
                    or (source is not None and (not isinstance(source,str) or source not in visible_sources))):
                raise ValueError("Invalid section")
            seen.add(key)
            size += len(body)
            if size > 750000:
                raise ValueError("Notebook too large")
            children = node.get("children")
            if nested and children != []:
                raise ValueError("Only two heading levels are supported")
            result.append(dict(id=key,title=title.strip(),html=clean_html(body),sourceId=source,kind=kind,
                               important=important,children=clean_nodes(children,True) if not nested else []))
        return result

    return dict(sections=clean_nodes(sections), acknowledged=acknowledged)


def visible_edition(edition, visible_sources):
    if edition is None:
        return None
    def prune(nodes):
        return [dict(node,children=prune(node["children"])) for node in nodes
                if node["sourceId"] is None or node["sourceId"] in visible_sources]
    return dict(edition,sections=prune(edition["sections"]))
