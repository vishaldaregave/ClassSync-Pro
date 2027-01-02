# -*- coding: utf-8 -*-
"""Class file library + the (user-invisible) knowledge index built from it.

Users upload course material (syllabus PDF, lecture slides, handouts, notes...) into a per-account library.
For every text-bearing file we extract plain text once and ask DeepSeek for a compact index
(topic / keywords / one-line summary). That index is the "knowledge base": it is never shown in the UI,
it only exists so that after a lecture we can decide *which* material is worth feeding into the summary.

Two ways material reaches the summary:
  * manual mode  -- the user ticks files themselves; we just load their text.
  * auto mode    -- we score every indexed file against the transcript locally (keyword/topic overlap,
                    no API call) and keep the few that clearly match.

Extraction is stdlib + poppler only: .txt/.md, .pdf (pdftotext), .docx / .pptx (they are zips of XML).
"""
import html
import json
import os
import re
import subprocess
import unicodedata
import zipfile

TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".log", ".json"}
DOC_EXT = {".pdf", ".docx", ".pptx"}
INDEXABLE = TEXT_EXT | DOC_EXT

MAX_TEXT = 200_000        # cap stored extracted text per file
MAX_MATERIAL = 12_000     # cap per-file text handed to the summarizer


def files_dir(records_root, owner_id):
    d = os.path.join(records_root, "class_files", owner_id or "owner")
    os.makedirs(d, exist_ok=True)
    return d


# ---------- text extraction ----------
def _xml_text(raw):
    """Strip XML tags, keeping paragraph breaks -- good enough for docx/pptx body text."""
    s = raw.decode("utf-8", "ignore")
    s = re.sub(r"</w:p>|</a:p>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s)


def extract_text(path, ext):
    """Plain text of one file; '' when the type carries no text (image/audio/video) or extraction fails."""
    ext = (ext or "").lower()
    try:
        if ext in TEXT_EXT:
            with open(path, encoding="utf-8", errors="ignore") as f:
                return f.read()[:MAX_TEXT]
        if ext == ".pdf":
            try:
                out = subprocess.run(["pdftotext", "-layout", "-q", path, "-"],
                                     capture_output=True, timeout=120)
                if out.returncode == 0 and out.stdout.strip():
                    return out.stdout.decode("utf-8", "ignore")[:MAX_TEXT]
            except FileNotFoundError:
                pass
            import pymupdf
            with pymupdf.open(path) as document:
                pieces, size = [], 0
                for page in document:
                    text = page.get_text()
                    pieces.append(text[:MAX_TEXT - size])
                    size += len(text)
                    if size >= MAX_TEXT:
                        break
                return "\n".join(pieces)[:MAX_TEXT]
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                return _xml_text(z.read("word/document.xml"))[:MAX_TEXT]
        if ext == ".pptx":
            parts = []
            with zipfile.ZipFile(path) as z:
                names = sorted((name for name in z.namelist()
                                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
                               key=lambda name: int(re.search(r"(\d+)\.xml$", name)[1]))
                for n in names:
                    parts.append(_xml_text(z.read(n)))
            return "\n\n".join(parts)[:MAX_TEXT]
    except Exception:
        return ""
    return ""


def text_path(d, fid):
    return os.path.join(d, fid + ".extracted.txt")


def save_text(d, fid, text):
    if not text or not text.strip():
        return False
    with open(text_path(d, fid), "w", encoding="utf-8") as f:
        f.write(text)
    return True


def load_text(d, fid, limit=MAX_MATERIAL):
    p = text_path(d, fid)
    if not os.path.exists(p):
        return ""
    try:
        with open(p, encoding="utf-8", errors="ignore") as f:
            return f.read()[:limit]
    except Exception:
        return ""


# ---------- hidden knowledge index ----------
_INDEX_SYS = (
    "You are indexing reference materials for a lecture notes app (this index is internal and used to match materials with lectures).\n"
    "Given an excerpt of course material, output strict JSON:\n"
    '{"topic": "Course or domain topic (one sentence)", '
    '"keywords": ["Representative keywords and terms (8-20 items)"], '
    '"summary": "Summary of what this document covers (2-3 sentences)"}.\n'
    "keywords must be specific (technical terms, chapter names, formulas, names); avoid generic words. Output strict JSON only.")


def build_index(ds, name, text):
    """Ask DeepSeek for {topic, keywords, summary}; returns {} when unavailable."""
    text = (text or "").strip()
    if not text or not getattr(ds, "ready", False):
        return {}
    head = text[:6000]
    tail = text[-2000:] if len(text) > 8000 else ""
    body = f"Document Filename: {name}\n\nExcerpt:\n{head}" + (f"\n…\n{tail}" if tail else "")
    try:
        out = ds._chat(_INDEX_SYS, body, temperature=0.1)
    except Exception:
        return {}
    if not isinstance(out, dict):
        return {}
    kws = [str(k).strip() for k in (out.get("keywords") or []) if str(k).strip()]
    return {
        "topic": str(out.get("topic", "")).strip(),
        "keywords": kws[:30],
        "summary": str(out.get("summary", "")).strip(),
    }


# ---------- local relevance scoring (auto mode, no API call) ----------
_STOP = set(["the", "and", "or", "in", "on", "at", "to", "for", "of", "with", "by", "from", "is", "are", "was", "were", "this", "that", "it", "we", "you", "they"])
_TERM_STOP = _STOP | {
    "a", "an", "as", "be", "been", "being", "but", "can", "could", "do", "does", "each",
    "have", "has", "if", "into", "its", "may", "might", "more", "most", "not", "only",
    "other", "our", "should", "some", "such", "than", "then", "there", "these", "those",
    "through", "under", "very", "when", "where", "which", "while", "will", "would",
    "और", "आहे", "आणि", "का", "की", "के", "को", "में", "से", "पर", "यह", "है",
    "हैं", "था", "थी", "हो", "चे", "ची", "मध्ये",
}
_TITLE_STOP = _TERM_STOP | {"chapter", "lecture", "notes", "part", "slides", "syllabus", "unit", "week"}


def _unicode_words(value):
    """Split on Unicode categories while retaining letters and attached combining marks."""
    result, current = [], []
    for char in str(value or ""):
        category = unicodedata.category(char)
        if category[0] in ("L", "N", "M"):
            if category[0] != "M" or current:
                current.append(char)
        elif current:
            result.append("".join(current))
            current = []
    if current:
        result.append("".join(current))
    return result


def _terms(s):
    """Unicode word set with CJK bigrams, preserving course matching across scripts."""
    s = (s or "").casefold()
    out = set()
    for word in _unicode_words(s):
        if len(word) > 1 and any(unicodedata.category(char).startswith("L") for char in word):
            out.add(word)
    han = re.findall(r"[\u4e00-\u9fff]+", s)
    for run in han:
        for i in range(len(run) - 1):
            bg = run[i:i + 2]
            if bg not in _STOP:
                out.add(bg)
    return out


def _context_terms(value):
    return {
        term for term in _terms(value)
        if term not in _TERM_STOP
        and (len(term) >= 4 or ("\u0900" <= term[0] <= "\u097f" and len(term) >= 2))
    }


def extract_keyterms(name, text, limit=80):
    """Extract a bounded, deterministic vocabulary set from an already-authorized text file."""
    text = (text or "")[:MAX_TEXT]
    ranked = {}

    def add(value, priority):
        term = " ".join(str(value or "").strip(" \t\r\n,;:.-–—()[]{}").split())
        words = _unicode_words(term)
        if (not 2 <= len(term) <= 60 or not 1 <= len(words) <= 5
                or all(word.casefold() in _TERM_STOP for word in words)):
            return
        key = term.casefold()
        previous = ranked.get(key)
        if previous is None or priority < previous[0]:
            ranked[key] = (priority, term)

    for line in text.splitlines():
        match = re.match(
            r"^\s*(?:glossary|key\s*terms?|keywords?|terminology)\s*[:\-]\s*(.+?)\s*$",
            line, re.IGNORECASE,
        )
        if match:
            for item in re.split(r"[,;|]", match.group(1)):
                add(item, 0)
        elif ":" in line:
            definition = line.split(":", 1)[0].strip()
            definition_words = _unicode_words(definition)
            if (1 <= len(definition_words) <= 5
                    and any(len(word) >= 3 for word in definition_words)):
                add(definition, 0)

    title = os.path.splitext(os.path.basename(name or ""))[0]
    title_words = [word for word in _unicode_words(title)
                   if word.casefold() not in _TITLE_STOP and not word.isdigit()]
    if title_words:
        add(" ".join(title_words), 1)

    for acronym in re.findall(r"\b[A-Z][A-Z0-9+#./-]{1,9}\b", text):
        add(acronym, 1)

    tokens = _unicode_words(text)
    counts = {}
    display = {}
    for token in tokens:
        key = token.casefold()
        if len(key) >= 4 and key not in _TERM_STOP:
            counts[key] = counts.get(key, 0) + 1
            display.setdefault(key, token)
    for size in range(2, 5):
        phrases = {}
        for index in range(len(tokens) - size + 1):
            parts = tokens[index:index + size]
            folded = [part.casefold() for part in parts]
            if any(part in _TERM_STOP for part in folded):
                continue
            phrase = " ".join(folded)
            phrases[phrase] = phrases.get(phrase, 0) + 1
            display.setdefault(phrase, " ".join(parts))
        for phrase, count in phrases.items():
            if count >= 2:
                add(display[phrase], 2)
    for term, count in counts.items():
        if count >= 2:
            add(display[term], 3)

    return [value for _, value in sorted(ranked.values(), key=lambda item: (item[0], item[1].casefold(), item[1]))[:limit]]


def contextual_keyterms(context, index_map, files, limit=120):
    """Return indexed terms only from documents whose name/topic matches the active course context."""
    context_terms = _context_terms(context)
    if not context_terms:
        return []
    result, seen = [], set()
    for item in files or []:
        fid = item.get("id")
        index = (index_map or {}).get(fid)
        if not isinstance(index, dict):
            continue
        source_terms = _context_terms(
            str(item.get("name") or "") + " " + str(index.get("topic") or "")
        )
        overlap = context_terms & source_terms
        if len(overlap) < 2 and not any(len(term) >= 10 for term in overlap):
            continue
        terms = index.get("keyterms") or index.get("keywords") or []
        for term in terms:
            clean = " ".join(str(term).split())
            key = clean.casefold()
            if clean and key not in seen:
                seen.add(key)
                result.append(clean)
                if len(result) >= limit:
                    return result
    return result


def lexical_index(name, text):
    from collections import Counter
    candidates = Counter(_unicode_words(text.casefold()))
    keywords = [word for word, _ in candidates.most_common() if len(word) >= 2 and word not in _TERM_STOP][:30]
    return {"topic": name, "keywords": keywords, "keyterms": extract_keyterms(name, text), "summary": ""}


def score_file(transcript_terms, idx, name=""):
    """0..1 relevance of one indexed file to the lecture. Keywords weigh most, then topic/summary/filename."""
    if not transcript_terms:
        return 0.0
    kw = idx.get("keywords") or []
    hit_kw = 0
    for k in kw:
        kt = _terms(k) - _TERM_STOP
        if kt and len(kt & transcript_terms) >= max(1, len(kt) // 2):
            hit_kw += 1
    kw_score = hit_kw / max(4, len(kw)) if kw else 0.0

    def overlap(text):
        t = _terms(text) - _TERM_STOP
        return len(t & transcript_terms) / len(t) if t else 0.0

    topic_score = overlap(idx.get("topic", ""))
    sum_score = overlap(idx.get("summary", ""))
    name_score = overlap(os.path.splitext(name or "")[0])
    return min(1.0, 0.55 * kw_score + 0.2 * topic_score + 0.15 * sum_score + 0.10 * name_score)


def pick_relevant(transcript, index_map, files, top_n=3, threshold=0.18):
    """Auto mode: rank indexed files against the transcript, keep the clear matches.
    index_map: {fid: index dict}; files: the library metadata list. Returns [(fid, name, score)]."""
    terms = _terms(transcript) - _TERM_STOP
    if not terms:
        return []
    by_id = {f.get("id"): f for f in (files or [])}
    scored = []
    for fid, idx in (index_map or {}).items():
        if fid not in by_id or not isinstance(idx, dict):
            continue
        s = score_file(terms, idx, by_id[fid].get("name", ""))
        if s >= threshold:
            scored.append((fid, by_id[fid].get("name", ""), round(s, 3)))
    scored.sort(key=lambda x: -x[2])
    return scored[:top_n]


def load_materials(d, picks, files):
    """[(fid, name, score)] or [fid] -> [{name, text}] for the summarizer (skips files with no text)."""
    by_id = {f.get("id"): f for f in (files or [])}
    out = []
    for p in (picks or []):
        fid = p[0] if isinstance(p, (list, tuple)) else p
        meta = by_id.get(fid)
        if meta is None:
            continue
        txt = load_text(d, fid)
        ext = meta.get("ext")
        if not txt.strip() and isinstance(ext, str) and ext in INDEXABLE:
            # Upload indexing is asynchronous. Allow immediate use of an owned file.
            txt = extract_text(os.path.join(d, fid + ext), ext)[:MAX_MATERIAL]
        if txt.strip():
            out.append({"id": fid, "name": meta.get("name") or fid, "text": txt})
    return out
