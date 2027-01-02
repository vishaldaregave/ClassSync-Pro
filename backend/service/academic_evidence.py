"""Bounded, account-agnostic helpers for already-authorized lecture text."""

import math
import re
from collections import Counter


def words(text):
    return re.findall(r"[^\W_]+", text.casefold())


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
                     "start": line.get("start", 0), "text": " ".join(line["text"].split())})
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
    quote = " ".join(quote.split())
    row = by_id[identifier]
    if len(quote) < 8 or quote not in row["text"]:
        return None
    return {**row, "quote": quote}


def retrieve(rows, question, budget):
    stop = {"what", "did", "the", "a", "an", "was", "is", "were", "of", "to", "at", "in",
            "and", "about", "teacher", "explain", "me", "how", "which"}
    query = set(words(question)) - stop
    timestamp = re.search(r"(?<!\d)(?:(\d{1,2}):)?(\d{1,2}):([0-5]\d)(?!\d)", question)
    seconds = (3600 * int(timestamp[1] or 0) + 60 * int(timestamp[2]) + int(timestamp[3])) if timestamp else None
    vocabulary = [set(words(row["text"])) for row in rows]
    frequencies = Counter(word for terms in vocabulary for word in terms & query)
    scored = []
    for index, (row, terms) in enumerate(zip(rows, vocabulary)):
        score = sum(math.log1p(len(rows) / frequencies[word]) for word in query & terms)
        start = row.get("start")
        if seconds is not None and type(start) in (int, float) and abs(start - seconds) <= 35:
            score += 5 / (1 + abs(start - seconds) / 5)
        if score:
            scored.append((score, index))
    selected, size = [], 0
    for _, index in sorted(scored, key=lambda pair: (-pair[0], pair[1]))[:12]:
        width = len(display(rows[index]).encode("utf-8")) + 1
        if size + width <= budget:
            selected.append(index)
            size += width
    return [rows[index] for index in sorted(selected)]
