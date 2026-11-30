"""Extract a notebook outline and repeated teaching points from ordered transcript chunks."""
import math
import re
from collections import Counter


def lines(value):
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [line for entry in value for line in lines(entry)]
    if isinstance(value, dict):
        for key in ("summary_vi", "text", "content", "title", "concept"):
            if value.get(key):
                return lines(value[key])
    return []


def transcript_definitions(content):
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", content or ""):
        match = re.match(r"^([^,.:;!?]{2,60}?)\s+(?:là|means|refers to|is defined as)\s+(.{4,})", sentence.strip(), re.I)
        if match:
            yield match[1], match[2]


def notebook(chunks, saved, keywords, *, bilingual=False):
    saved = saved or {}
    sentences = [s.strip() for chunk in chunks for s in re.split(r"(?<=[.!?])\s+|\n+", chunk) if s.strip()]
    unique = list(dict.fromkeys(sentences))
    def terms(s):
        return set(re.findall(r"\w{2,}", s.lower())) - set("là và của các cho thì với này một những chúng trong that the this and are with".split())
    frequency = Counter(token for sentence in sentences for token in terms(sentence))
    def score(sentence):
        words = terms(sentence)
        emphasis = re.search(r"\b(quan trọng|cần nhớ|nhấn mạnh|lưu ý|ghi nhớ|important|remember|key point)\b", sentence, re.I)
        return (bool(emphasis), sum(frequency[w] - 1 for w in words) / max(1, len(words)))
    ranked = sorted(unique, key=score, reverse=True)
    focus = lines(saved.get("key_takeaways")) or ranked[:5]
    notes = []
    for section in saved.get("lecture_structure") or []:
        if isinstance(section, dict) and section.get("title"):
            points = lines(section.get("summary_vi") or section.get("summary_en") or section.get("points"))
            if bilingual and section.get("summary_vi") and section.get("summary_en"):
                points = list(dict.fromkeys([*points, *lines(section["summary_en"])]))
            notes.append({"title": section["title"], "points": points})
    if not notes and unique:
        size = max(3, math.ceil(len(unique) / 8))
        for i in range(0, len(unique), size):
            group = unique[i:i + size]
            heading = max(group, key=score)
            notes.append({"title": heading, "points": [s for s in sorted(group, key=score, reverse=True) if s != heading][:4]})
    vocabulary = {}
    for entry in [*(saved.get("vocabulary") or []), *keywords]:
        if isinstance(entry, dict):
            term = entry.get("term_en") or entry.get("term")
            meaning = entry.get("explanation_vi") or entry.get("term_vi") or entry.get("definition_en") or entry.get("meaning")
            if term and meaning:
                vocabulary[term] = meaning
    for sentence in unique:
        for term, meaning in transcript_definitions(sentence):
            vocabulary.setdefault(term, meaning)
    return {"overview": saved.get("overview") or " ".join(sorted(ranked[:3], key=unique.index)),
            "notes": notes, "focus": focus,
            "vocabulary": [{"term": k, "meaning": v} for k, v in vocabulary.items()]}
