# -*- coding: utf-8 -*-
"""Offline highlighting engine for classroom transcripts.

Scored weighted rules across English, Hindi, Hinglish, and Marathi:
  1. Strong cue ("definitely on exam", "परीक्षा में जरूर आएगा", etc.)  +2
  2. Medium cue ("note that", "ध्यान दें", "लक्ष द्या")                +1
  3. Real definition ("is defined as", "कहा जाता है", etc.)            +2 (marked 'define')
     * Announcing a definition ("what is X", "की परिभाषा") does NOT count as a definition.
  4. Repeated emphasis (similar sentence within 90s)                  +1
  5. Homework / deadline ("assignment deadline", "अंतिम तिथि")        +1

Highlight threshold = 2.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.normpath(os.path.join(HERE, "..", "data", "emphasis_words.json"))
ACADEMIC_RULES = (
    ("exam", 4, r"\b(?:on the (?:exam|test)|exam (?:hint|question)|for the exam)\b"),
    ("deadline", 4, r"\b(?:due|deadline (?:is|for))\s+(?:on\s+|by\s+)?(?:next\s+)?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|tomorrow|tonight|\d{1,2}(?:[/:.-]\d{1,2})?)(?:\s+at\s+\d{1,2}(?::\d{2})?(?:\s*[ap]m)?)?\b"),
    ("assignment", 3, r"\b(?:submit|complete|finish|turn in)\s+(?:the\s+|your\s+)?(?:assignment|homework|lab report|problem set)(?:\s+\d+)?\b"),
    ("announcement", 3, r"\b(?:class|lecture|lab|exam)\s+(?:is|has been)\s+(?:cancelled|canceled|rescheduled|moved|postponed)\b"),
    ("formula", 3, r"\b[A-Za-z][A-Za-z0-9_]{0,8}\s*=\s*(?:[A-Za-z][A-Za-z0-9_]{0,9}|[0-9]+(?:\.\d+)?)(?:\s*[+*/^−-]\s*[A-Za-z0-9_]+){0,4}\b"),
)
ACADEMIC_PATTERNS = tuple((category, score, re.compile(pattern, re.IGNORECASE))
                          for category, score, pattern in ACADEMIC_RULES)
REASON_TYPES = {"strong_cue": ("emphasis", 3), "medium_cue": ("concept", 2),
                "definition": ("definition", 4), "deadline": ("deadline", 3)}


def _clean_tokens(s: str) -> List[str]:
    s = re.sub(r"[,\.!?;\:\s\u0964\u0965]+", " ", s.lower()).strip()
    return s.split()


def _jaccard_similarity(a: str, b: str) -> float:
    set_a = set(_clean_tokens(a))
    set_b = set(_clean_tokens(b))
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def rematch_spans(text, spans):
    """Re-anchor existing literal highlights to revised text."""
    candidates = {}
    for span in spans or ():
        cue = span.get("text", "")
        reason = span.get("reason", "")
        if not cue or not reason:
            continue
        for match in re.finditer(r"(?<!\w)" + re.escape(cue) + r"(?!\w)", text, re.IGNORECASE):
            candidates.setdefault((match.start(), match.end()), span)
    result = []
    end = 0
    for (start, stop), span in sorted(candidates.items(), key=lambda item: (item[0][0], -item[0][1])):
        if start >= end:
            result.append({**span, "start": start, "end": stop, "text": text[start:stop]})
            end = stop
    return result[:4]


class Highlighter:
    def __init__(self, cfg: Optional[Dict[str, Any]] = None, data_path: Optional[str] = None):
        cfg = cfg or {}
        h_cfg = cfg.get("highlight", {})
        self.enabled = h_cfg.get("enabled", True)
        self.data_path = data_path or DATA_FILE
        self._load_rules()
        self.key_score = h_cfg.get("key_score", self._data.get("threshold", 2))
        self.win = h_cfg.get("repeat_window_s", self._data.get("repeat_window_s", 90))
        self.rep_sim = h_cfg.get("repeat_similarity", self._data.get("repeat_similarity", 0.75))
        self.recent: List[Tuple[float, str]] = []
        self.terms = []

    def set_terms(self, terms):
        unique = sorted({term.strip() for term in terms if len(term.strip()) >= 4}, key=lambda term: (-len(term), term))
        self.terms = [re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE) for term in unique[:256]]

    def spans(self, text, reasons):
        if not self.enabled:
            return []
        candidates = []
        for category, score, pattern in ACADEMIC_PATTERNS:
            for match in pattern.finditer(text):
                if not re.search(r"\b(?:not|never|might|may)\s+(?:\w+\s+){0,3}$", text[max(0, match.start() - 42):match.start()], re.IGNORECASE):
                    candidates.append((match.start(), match.end(), category, score, "academic_context"))
        for reason in reasons:
            category, separator, cue = reason.partition(":")
            if separator and cue and category in REASON_TYPES:
                label, score = REASON_TYPES[category]
                for match in re.finditer(r"(?<!\w)" + re.escape(cue) + r"(?!\w)", text, re.IGNORECASE):
                    candidates.append((match.start(), match.end(), label, score, category))
        repeated = "repeated_emphasis" in reasons
        for pattern in self.terms:
            candidates.extend((match.start(), match.end(), "repeated_concept" if repeated else "terminology",
                               3 if repeated else 2, "repeated_emphasis" if repeated else "course_term")
                              for match in pattern.finditer(text))
        chosen = []
        for start, end, category, score, reason in sorted(candidates, key=lambda item: (-item[3], item[0] - item[1], item[0])):
            if all(end <= other["start"] or start >= other["end"] for other in chosen):
                chosen.append({"start": start, "end": end, "text": text[start:end], "reason": reason,
                               "category": category, "score": score})
                if len(chosen) == 4:
                    break
        return sorted(chosen, key=lambda span: span["start"])

    def _load_rules(self) -> None:
        if os.path.exists(self.data_path):
            try:
                with open(self.data_path, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
                    return
            except Exception as e:
                print(f"[highlight] Error loading {self.data_path}: {e}")
        self._data = {"threshold": 2, "repeat_window_s": 90, "repeat_similarity": 0.75, "rules": {}}

    def judge(self, text: str, t_sec: float = 0.0) -> Tuple[Optional[str], int, List[str]]:
        """Evaluate text for highlighting.

        Returns:
            Tuple of (kind, score, reasons), where kind is 'key', 'define', or None.
        """
        if not self.enabled or not text or not text.strip():
            return None, 0, []

        text_lower = text.lower().strip()
        score = 0
        reasons: List[str] = []
        is_define = False

        rules = self._data.get("rules", {})
        matched_strong: List[str] = []
        matched_medium: List[str] = []
        matched_deadlines: List[str] = []
        real_def_hits: List[str] = []
        announce_hits: List[str] = []

        for lang, lang_rules in rules.items():
            for cue in lang_rules.get("strong_cues", []):
                if cue.lower() in text_lower and cue not in matched_strong:
                    matched_strong.append(cue)
            for cue in lang_rules.get("medium_cues", []):
                if cue.lower() in text_lower and cue not in matched_medium:
                    matched_medium.append(cue)
            for cue in lang_rules.get("homework_deadlines", []):
                if cue.lower() in text_lower and cue not in matched_deadlines:
                    matched_deadlines.append(cue)
            for c in lang_rules.get("real_definitions", []):
                if c.lower() in text_lower and c not in real_def_hits:
                    real_def_hits.append(c)
            for c in lang_rules.get("announcements", []):
                if c.lower() in text_lower and c not in announce_hits:
                    announce_hits.append(c)

        # 1. Strong cue (+2)
        if matched_strong:
            score += 2
            reasons.append(f"strong_cue:{matched_strong[0]}")

        # 2. Medium cue (+1)
        if matched_medium:
            score += 1
            reasons.append(f"medium_cue:{matched_medium[0]}")

        # 3. Homework / Deadline (+1)
        if matched_deadlines:
            score += 1
            reasons.append(f"deadline:{matched_deadlines[0]}")

        # 4. Definition (+2) vs Announcement (0)
        if real_def_hits:
            score += 2
            is_define = True
            reasons.append(f"definition:{real_def_hits[0]}")
        elif announce_hits:
            # Announcing a definition without defining anything does not count
            pass

        # 5. Repeated emphasis (+1)
        self.recent = [(t, s) for (t, s) in self.recent if t_sec - t <= self.win]
        if len(text_lower) >= 10:
            for _, prev_text in self.recent:
                if _jaccard_similarity(text_lower, prev_text) >= self.rep_sim:
                    score += 1
                    reasons.append("repeated_emphasis")
                    break
        self.recent = (self.recent + [(t_sec, text_lower)])[-128:]

        if score < self.key_score:
            return None, score, reasons

        kind = "define" if is_define else "key"
        return kind, score, reasons
