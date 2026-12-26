# -*- coding: utf-8 -*-
"""Greek letters spoken in class -> their mathematical symbols.

Turns spoken Greek letter names in English and Hindi into symbols (alpha -> α,
beta -> β, theta -> θ, 2 pi -> 2π, अल्फा -> α, बीटा -> β, पाई -> π).

Protects ordinary everyday words (like "pie", "me", "new") from accidental replacement
by requiring math context (numbers, equations, trig functions, operators).
"""

from __future__ import annotations

import re
from typing import List, Tuple

GREEK_CHARS = "αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ"

_LETTERS = [
    ("α", None, ["alpha", "अल्फा", "अल्फ़ा"], []),
    ("β", None, ["beta", "बीटा"], []),
    ("γ", "Γ", ["gamma", "गामा"], []),
    ("δ", "Δ", ["delta", "डेल्टा"], []),
    ("ε", None, ["epsilon", "एप्सिलॉन", "एप्सीलोन"], []),
    ("ζ", None, ["zeta", "जेटा"], []),
    ("η", None, ["eta", "ईटा"], []),
    ("θ", "Θ", ["theta", "थीटा"], []),
    ("ι", None, ["iota", "आयोटा"], []),
    ("κ", None, ["kappa", "कप्पा"], []),
    ("λ", "Λ", ["lambda", "लैम्ब्डा", "लैम्बडा"], []),
    ("μ", None, ["micro", "म्यू"], ["mu"]),
    ("ν", None, [], ["nu", "न्यू"]),
    ("ξ", "Ξ", ["xi", "जाई"], []),
    ("π", "Π", ["पाई"], ["pi", "pie"]),
    ("ρ", None, ["rho", "रो"], []),
    ("σ", "Σ", ["sigma", "सिग्मा"], []),
    ("τ", None, ["tau", "टाऊ"], []),
    ("υ", None, ["upsilon", "अप्सिलॉन"], []),
    ("φ", "Φ", ["phi", "फाई"], []),
    ("χ", None, ["chi", "काई"], []),
    ("ψ", "Ψ", ["psi", "साई"], []),
    ("ω", "Ω", ["omega", "ओमेगा"], []),
]

# Only math digits, Greek symbols, and arithmetic operators count as math context
_MATH_SYMBOLS = r"0-9" + GREEK_CHARS + r"+\-×÷*/=＝<>≤≥≠\^_()\(\)'′·²³√∞∫∑∂"
_MATH_WORDS_BEFORE = (
    r"(?:[" + _MATH_SYMBOLS + r"]\s*|"
    r"\b(?:sin|cos|tan|cot|sec|cosec|log|exp|plus|minus|times|divided by|equals|equal to)\s*|"
    r"(?:गुणा|भाग|बराबर|धन|ऋण)\s*)$"
)
_MATH_WORDS_AFTER = (
    r"^(?:\s*[" + _MATH_SYMBOLS + r"]|"
    r"\s*\b(?:squared|cubed|power|square|plus|minus|times|equals)\b|"
    r"\s*(?:का स्क्वायर|का वर्ग|का मान|बराबर))"
)

_MATH_BEFORE = re.compile(_MATH_WORDS_BEFORE, re.IGNORECASE)
_MATH_AFTER = re.compile(_MATH_WORDS_AFTER, re.IGNORECASE)

_FORMS = {}  # spoken form -> (lower, upper, needs_context)
for _low, _cap, _free, _ctx in _LETTERS:
    for _n in _free:
        _FORMS[_n.lower()] = (_low, _cap, False)
    for _n in _ctx:
        _FORMS[_n.lower()] = (_low, _cap, True)

# Match spoken names flanked by non-alphanumeric boundaries
_SORTED_KEYS = sorted(_FORMS.keys(), key=len, reverse=True)
_PATTERN = re.compile(
    r"(?<![A-Za-z0-9\u0900-\u097F])"
    r"(?:(capital|कैपिटल)\s+)?"
    r"(" + "|".join(re.escape(k) for k in _SORTED_KEYS) + r")"
    r"(?![A-Za-z0-9\u0900-\u097F])",
    re.IGNORECASE,
)


def _in_maths(text: str, start: int, end: int) -> bool:
    return bool(_MATH_BEFORE.search(text[:start]) or _MATH_AFTER.search(text[end:]))


def normalize(text: str) -> Tuple[str, List[Tuple[str, str]]]:
    """Replace spoken Greek letter names with symbols, returning (text, changes)."""
    if not text:
        return text, []

    changes: List[Tuple[str, str]] = []

    def replacer(match: re.Match) -> str:
        prefix = (match.group(1) or "").strip().lower()
        spoken = match.group(2).lower()
        low, cap, needs_ctx = _FORMS[spoken]

        if needs_ctx and not _in_maths(match.string, match.start(), match.end()):
            return match.group(0)

        is_capital = prefix in ("capital", "कैपिटल")
        if is_capital and cap:
            sym = cap
        elif is_capital:
            sym = low
        else:
            sym = low

        changes.append((match.group(0), sym))
        return sym

    result = _PATTERN.sub(replacer, text)
    return result, changes


def spoken_names() -> List[str]:
    """List of spoken names for ASR hotword biasing."""
    names = []
    for _, _, free, ctx in _LETTERS:
        names.extend(free)
        names.extend(ctx)
    return names
