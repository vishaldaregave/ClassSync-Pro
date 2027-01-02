"""Bounded, account-agnostic helpers for already-authorized academic sources."""

import math
import re
import unicodedata
from collections import Counter

_STOP = set("""
a an the and or in on at of to for from by with is are was were be it this that
what which who where when why how did does do about explain tell me teacher
और है हैं था थी थे यह ये वह वे की का के को से में पर बारे क्या कैसे कौन कब क्यों बताइए समझाइए
आणि आहे आहेत होता होती होते हे ही चा ची चे मध्ये वर काय कसे कसा कोण कोणती कधी कशामुळे सांगा समजावून
""".split())

# Search aliases only. These never rewrite the transcript or its quotations.
_ALIASES = (
    ("cache", "कैश", "कैशे", "कॅश", "कॅशे", "कॅशमध्ये", "कॅशचा"),
    ("memory", "मेमोरी", "मेमरी", "स्मृति", "स्मृती"),
    ("queue", "क्यू", "कतार", "रांग", "रांगेत"),
    ("thread", "थ्रेड", "थ्रेड्स"),
    ("voltage", "वोल्टेज", "व्होल्टेज"),
    ("resistance", "प्रतिरोध", "रोध"),
    ("equation", "समीकरण"),
)
_ALIAS_KEYS = {form: forms[0] for forms in _ALIASES for form in forms}
_ABBREVIATION = re.compile(r"(?:\b(?:e\.g|i\.e|etc|vs|dr|mr|mrs|ms|prof|no|fig|eq|approx|डॉ|प्रो|उदा)|\b[A-Z])$", re.I)
_BOUNDARY = re.compile(r"[।॥。！？!?]+|(?<!\.)\.{1,}")
_PROTECTED = re.compile(r"`[^`\n]+`|\$[^$\n]+\$|https?://[^\s।॥]+", re.I)


def words(text):
    """Search tokens with attached vowel signs, viramas and other combining marks."""
    result, token = [], []
    for char in unicodedata.normalize("NFC", text.casefold()):
        kind = unicodedata.category(char)[0]
        if kind in ("L", "N") or (token and (kind == "M" or char in "\u200c\u200d")):
            token.append(char)
        elif token:
            result.append("".join(token))
            token.clear()
    if token:
        result.append("".join(token))
    return result


def keywords(text):
    return {_ALIAS_KEYS.get(word, word) for word in words(text) if word not in _STOP}


def sentence_spans(text):
    """Academic sentence slices preserve exact text and avoid common math/code breaks."""
    protected = iter(_PROTECTED.finditer(text))
    current = next(protected, None)
    start = 0
    for match in _BOUNDARY.finditer(text):
        while current and current.end() <= match.start():
            current = next(protected, None)
        if current and current.start() <= match.start() < current.end():
            if not current.group().startswith(("http://", "https://")) or match.end() < current.end():
                continue
        end = match.end()
        while end < len(text) and text[end] in "\"'”’)]}":
            end += 1
        if match.group().startswith("."):
            if end < len(text) and not text[end].isspace():
                continue
            if match.group() == "." and _ABBREVIATION.search(text[:match.start()]):
                continue
        sentence = text[start:end].strip()
        if sentence:
            yield sentence
        start = end
    if text[start:].strip():
        yield text[start:].strip()


def lecture_rows(lines):
    rows = []
    ids = set()
    for index, line in enumerate(lines, 1):
        if not isinstance(line, dict) or not isinstance(line.get("text"), str) or not line["text"].strip():
            continue
        identifier = line.get("id", index)
        if type(identifier) is not int or identifier in ids:
            raise ValueError("Transcript requires unique integer line IDs")
        ids.add(identifier)
        rows.append({"line_id": identifier, "ts": str(line.get("ts", "")),
                     "start": line.get("start", 0), "text": line["text"]})
    return rows


def display(row):
    return f"[{row['line_id']}|{row['ts']}] {row['text']}"


def batches(rows, budget):
    current, size = [], 0
    for row in rows:
        width = len(display(row).encode("utf-8")) + 1
        if width > budget:
            raise ValueError("A transcript line exceeds the academic context budget; split it first")
        if current and size + width > budget:
            yield current
            current, size = [], 0
        current.append(row)
        size += width
    if current:
        yield current


def exact_evidence(item, by_id):
    if not isinstance(item, dict):
        return None
    identifier, quote = item.get("line_id"), item.get("quote")
    if type(identifier) is not int or identifier not in by_id or not isinstance(quote, str):
        return None
    row = by_id[identifier]
    if len(quote.strip()) < 4 or quote not in row["text"]:
        return None
    return {**row, "quote": quote}


def retrieve(rows, question, budget):
    query = keywords(question)
    timestamp = re.search(r"(?<!\d)(?:(\d{1,2}):)?(\d{1,2}):([0-5]\d)(?!\d)", question)
    seconds = (3600 * int(timestamp[1] or 0) + 60 * int(timestamp[2]) + int(timestamp[3])) if timestamp else None
    vocabulary = [keywords(row["text"]) for row in rows]
    frequencies = Counter(word for terms in vocabulary for word in terms & query)
    scored = []
    for index, (row, terms) in enumerate(zip(rows, vocabulary)):
        score = sum(math.log1p(len(rows) / frequencies[word]) for word in sorted(query & terms))
        start = row.get("start")
        if seconds is not None and row.get("ts") and type(start) in (int, float) and abs(start - seconds) <= 35:
            score += 5 / (1 + abs(start - seconds) / 5)
        if score:
            scored.append((score, index))
    selected, size = [], 0
    for _, index in sorted(scored, key=lambda pair: (-pair[0], pair[1])):
        width = len(display(rows[index]).encode("utf-8")) + 1
        if size + width <= budget:
            selected.append(index)
            size += width
            if len(selected) == 12:
                break
    return [rows[index] for index in sorted(selected)]
