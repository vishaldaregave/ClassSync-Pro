# -*- coding: utf-8 -*-
"""Phonetic and fuzzy term correction for Indian syllabus subjects.

Replaces Chinese homophone logic with fuzzy/phonetic matching tailored for
CBSE/ICSE/State boards and Engineering terms (Maths, Physics, Chemistry, EE, CS).
Maintains raw text and corrected text separately.
Includes a length guard rejecting rewrites that change string length by > 40%.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
SUBJECT_TERMS_PATH = os.path.normpath(os.path.join(HERE, "..", "data", "subject_terms.json"))
COURSE_ALIASES = {
    "cash memory": ("cache memory", re.compile(r"\b(cpu|processor|latency|cache)\b", re.IGNORECASE)),
    "my sequel": ("mysql", re.compile(r"\b(database|query|sql|server)\b", re.IGNORECASE)),
    "pie torch": ("pytorch", re.compile(r"\b(tensor|python|training|model)\b", re.IGNORECASE)),
    "dead lock": ("deadlock", re.compile(r"\b(thread|process|mutex|resource)\b", re.IGNORECASE)),
    "round robbin": ("round robin", re.compile(r"\b(schedul\w*|quantum|cpu|process)\b", re.IGNORECASE)),
    "see pee you": ("cpu", re.compile(r"\b(processor|schedul\w*|instruction|cache)\b", re.IGNORECASE)),
}


def _phonetic_key(word: str) -> str:
    """Compute simplified phonetic representation for phonetic fuzzy matching."""
    w = word.lower().strip()
    if not w:
        return ""
    # Standard English / transliteration phonetic normalizations
    w = re.sub(r"ph", "f", w)
    w = re.sub(r"sch", "sh", w)
    w = re.sub(r"ch", "k", w)
    w = re.sub(r"ck", "k", w)
    w = re.sub(r"c([eiy])", r"s\1", w)
    w = re.sub(r"c", "k", w)
    w = re.sub(r"q", "k", w)
    w = re.sub(r"x", "ks", w)
    w = re.sub(r"dg", "j", w)
    w = re.sub(r"d([eiy])", r"j\1", w)
    w = re.sub(r"gh", "g", w)
    # Collapse double characters
    w = re.sub(r"([a-z])\1+", r"\1", w)
    # Soundex-style consonant skeleton (keep first letter, drop vowels)
    first = w[0]
    rest = re.sub(r"[aeiouywh]", "", w[1:])
    return (first + rest)[:6]


def _levenshtein(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return _levenshtein(s2, s1)
    if len(s2) == 0:
        return len(s1)
    previous_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    return previous_row[-1]


def length_guard(raw: str, corrected: str, max_change_ratio: float = 0.40) -> bool:
    """Return True if rewrite length difference is within allowable ratio (<= 40%)."""
    raw_len = max(len(raw.strip()), 1)
    corr_len = len(corrected.strip())
    diff = abs(corr_len - raw_len)
    return (diff / raw_len) <= max_change_ratio


class TermFixer:
    def __init__(
        self,
        terms: Optional[List[str]] = None,
        subjects: Optional[List[str]] = None,
        fuzzy: bool = True,
        max_length_change: float = 0.40,
        include_builtin: bool = True,
    ):
        self.fuzzy = fuzzy
        self.max_length_change = max_length_change
        self.terms: List[str] = []
        self._term_map: Dict[str, str] = {}  # lower_term -> original_case_term
        self._phonetic_map: Dict[str, List[str]] = {}

        # 1. Load from subject_terms.json if available
        loaded_terms: List[str] = []
        if include_builtin and os.path.exists(SUBJECT_TERMS_PATH):
            try:
                with open(SUBJECT_TERMS_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if subjects:
                        for s in subjects:
                            loaded_terms.extend(data.get(s, []))
                    else:
                        for sub_terms in data.values():
                            if isinstance(sub_terms, list):
                                loaded_terms.extend(sub_terms)
            except Exception as e:
                print(f"[term_fix] Error loading {SUBJECT_TERMS_PATH}: {e}")

        # 2. Add explicitly passed terms
        all_terms = loaded_terms + (terms or [])
        seen: Set[str] = set()
        for t in all_terms:
            clean = t.strip()
            if len(clean) >= 3 and clean.lower() not in seen:
                seen.add(clean.lower())
                self.terms.append(clean)
                self._term_map[clean.lower()] = clean
                # Index by phonetic key of each word in the term
                p_key = _phonetic_key(clean)
                if p_key:
                    self._phonetic_map.setdefault(p_key, []).append(clean)

        # Sort terms by length descending for greedy longest matching
        self.terms.sort(key=lambda x: len(x), reverse=True)

    def fix(self, text: str) -> Tuple[str, str, List[Tuple[str, str]]]:
        raw, corrected, details = self.fix_with_details(text)
        return raw, corrected, [(edit["original"], edit["replacement"]) for edit in details]

    def fix_with_details(self, text: str):
        """Perform term correction while retaining raw text and corrected text separately.

        Returns:
            Tuple of (raw_text, corrected_text, changes).
            If a rewrite changes length by more than 40%, the length guard rejects it.
        """
        if not text or not self.terms:
            return text, text, []

        raw_text = text
        changes = []
        tokens = re.findall(r"\w+|[^\w\s]|\s+", text)
        offsets = [0]
        for token in tokens:
            offsets.append(offsets[-1] + len(token))

        def record(start, stop, replacement, method, confidence):
            changes.append({"start": offsets[start], "end": offsets[stop],
                            "original": text[offsets[start]:offsets[stop]], "replacement": replacement,
                            "method": method, "confidence": confidence})

        out_tokens: List[str] = []
        i = 0
        n = len(tokens)

        while i < n:
            tok = tokens[i]
            # Only start matching on word tokens so leading whitespace/punctuation is preserved intact.
            if not re.match(r"^\w+$", tok):
                out_tokens.append(tok)
                i += 1
                continue

            matched = False
            # Build up to 4-word contiguous spans: word (space word){0..3}
            spans: List[Tuple[int, str]] = []
            end_idx = i
            phrase_parts = [tok]
            spans.append((i + 1, tok))
            for _ in range(3):
                if end_idx + 2 < n and tokens[end_idx + 1].isspace() and re.match(r"^\w+$", tokens[end_idx + 2]):
                    phrase_parts.append(" ")
                    phrase_parts.append(tokens[end_idx + 2])
                    end_idx += 2
                    spans.append((end_idx + 1, "".join(phrase_parts)))
                else:
                    break

            for next_idx, phrase in reversed(spans):
                phrase_lower = phrase.lower()

                # A configured acronym may be spoken as separated letter names ("A P I").
                # Only accept a complete one-letter sequence, never approximate arbitrary words.
                letters = re.sub(r"[^a-z0-9]", "", phrase_lower)
                if (len(phrase.split()) >= 2
                        and all(len(part) == 1 for part in phrase.split())
                        and letters):
                    acronym = next((term for term in self.terms
                                    if re.fullmatch(r"[A-Z0-9]{2,10}", term)
                                    and term.casefold() == letters), None)
                    if acronym:
                        record(i, next_idx, acronym, "spoken_acronym", 1.0)
                        out_tokens.append(acronym)
                        i = next_idx
                        matched = True
                        break

                # Exact case-insensitive match
                if phrase_lower in self._term_map:
                    canonical = self._term_map[phrase_lower]
                    if phrase != canonical:
                        record(i, next_idx, canonical, "vocabulary", 1.0)
                    out_tokens.append(canonical)
                    i = next_idx
                    matched = True
                    break

                alias = COURSE_ALIASES.get(phrase_lower) if self.fuzzy else None
                left, right = offsets[i], offsets[next_idx]
                before = re.split(r"[.!?;\n]", raw_text[max(0, left - 64):left])[-1]
                after = re.split(r"[.!?;\n]", raw_text[right:right + 64])[0]
                local_context = before + " " + after
                if alias and alias[0] in self._term_map and alias[1].search(local_context):
                    canonical = self._term_map[alias[0]]
                    record(i, next_idx, canonical, "contextual_alias", 0.9)
                    out_tokens.append(canonical)
                    i = next_idx
                    matched = True
                    break

                # Fuzzy / Phonetic match (never strip valid English plural suffixes)
                if self.fuzzy and alias is None and " " in phrase_lower and phrase_lower.isascii() and len(phrase_lower) >= 8:
                    p_key = _phonetic_key(phrase_lower)
                    candidates = self._phonetic_map.get(p_key, [])
                    matches = []
                    for candidate in candidates:
                        cand_lower = candidate.lower()
                        if phrase_lower in (cand_lower + "s", cand_lower + "es") or cand_lower in (phrase_lower + "s", phrase_lower + "es"):
                            continue
                        max_dist = 1
                        dist = _levenshtein(phrase_lower, cand_lower)
                        if dist <= max_dist and phrase != candidate:
                            matches.append((dist, candidate))
                    matches.sort()
                    if matches and (len(matches) == 1 or matches[0][0] < matches[1][0]):
                        candidate = matches[0][1]
                        record(i, next_idx, candidate, "phonetic_phrase", 0.8)
                        out_tokens.append(candidate)
                        i = next_idx
                        matched = True
                        break

            if not matched:
                out_tokens.append(tok)
                i += 1

        corrected_text = "".join(out_tokens)

        # Apply Length Guard: reject rewrites changing length by > 40%
        if not length_guard(raw_text, corrected_text, self.max_length_change):
            print(f"[term_fix] Length guard triggered: raw={len(raw_text)}, corrected={len(corrected_text)}. Rejecting.")
            return raw_text, raw_text, []

        return raw_text, corrected_text, changes
