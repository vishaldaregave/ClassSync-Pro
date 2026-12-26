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
    ):
        self.fuzzy = fuzzy
        self.max_length_change = max_length_change
        self.terms: List[str] = []
        self._term_map: Dict[str, str] = {}  # lower_term -> original_case_term
        self._phonetic_map: Dict[str, List[str]] = {}

        # 1. Load from subject_terms.json if available
        loaded_terms: List[str] = []
        if os.path.exists(SUBJECT_TERMS_PATH):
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
        """Perform term correction while retaining raw text and corrected text separately.

        Returns:
            Tuple of (raw_text, corrected_text, changes).
            If a rewrite changes length by more than 40%, the length guard rejects it.
        """
        if not text or not self.terms:
            return text, text, []

        raw_text = text
        changes: List[Tuple[str, str]] = []
        words = re.findall(r"\w+|[^\w\s]|\s+", text)

        out_words: List[str] = []
        i = 0
        n = len(words)

        while i < n:
            word = words[i]
            matched = False

            # Check multi-word phrase matching up to 4 words
            for window in (4, 3, 2, 1):
                if i + window <= n:
                    phrase = "".join(words[i : i + window]).strip()
                    phrase_lower = phrase.lower()

                    # Exact case-insensitive match
                    if phrase_lower in self._term_map:
                        canonical = self._term_map[phrase_lower]
                        if phrase != canonical:
                            changes.append((phrase, canonical))
                            out_words.append(canonical)
                            i += window
                            matched = True
                            break

                    # Fuzzy / Phonetic match
                    if self.fuzzy and len(phrase_lower) >= 4:
                        p_key = _phonetic_key(phrase_lower)
                        candidates = self._phonetic_map.get(p_key, [])
                        for candidate in candidates:
                            # Verify Levenshtein edit distance
                            cand_lower = candidate.lower()
                            max_dist = 2 if len(cand_lower) >= 6 else 1
                            dist = _levenshtein(phrase_lower, cand_lower)
                            if dist <= max_dist and phrase != candidate:
                                changes.append((phrase, candidate))
                                out_words.append(candidate)
                                i += window
                                matched = True
                                break
                    if matched:
                        break

            if not matched:
                out_words.append(word)
                i += 1

        corrected_text = "".join(out_words)

        # Apply Length Guard: reject rewrites changing length by > 40%
        if not length_guard(raw_text, corrected_text, self.max_length_change):
            print(f"[term_fix] Length guard triggered: raw={len(raw_text)}, corrected={len(corrected_text)}. Rejecting.")
            return raw_text, raw_text, []

        return raw_text, corrected_text, changes
