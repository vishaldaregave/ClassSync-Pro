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


def _clean_tokens(s: str) -> List[str]:
    s = re.sub(r"[,\.!?;\:\s\u0964\u0965]+", " ", s.lower()).strip()
    return s.split()


def _jaccard_similarity(a: str, b: str) -> float:
    set_a = set(_clean_tokens(a))
    set_b = set(_clean_tokens(b))
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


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
        for reason in reasons:
            category, separator, cue = reason.partition(":")
            if separator and cue:
                for match in re.finditer(r"(?<!\w)" + re.escape(cue) + r"(?!\w)", text, re.IGNORECASE):
                    candidates.append((match.start(), match.end(), category))
        for pattern in self.terms:
            candidates.extend((match.start(), match.end(), "course_term") for match in pattern.finditer(text))
        spans = []
        last_end = 0
        for start, end, reason in sorted(candidates, key=lambda candidate: (candidate[0], -candidate[1])):
            if start >= last_end:
                spans.append({"start": start, "end": end, "text": text[start:end], "reason": reason})
                last_end = end
        return spans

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
        self.recent.append((t_sec, text_lower))

        if score < self.key_score:
            return None, score, reasons

        kind = "define" if is_define else "key"
        return kind, score, reasons
