# -*- coding: utf-8 -*-
"""Unit tests for Indian syllabus term correction and length guard."""

import unittest
import sys
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.normpath(os.path.join(HERE, "..", "service"))
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from term_fix import TermFixer, length_guard


class TestTermFixer(unittest.TestCase):
    def setUp(self):
        self.tf = TermFixer(
            terms=["Schrodinger equation", "Thevenin theorem", "Kirchhoff current law", "eigenvalue", "diffraction"],
            fuzzy=True,
            max_length_change=0.40,
        )

    def test_canonical_casing_fix(self):
        raw = "we solve the thevenin theorem in this circuit."
        raw_out, corr_out, changes = self.tf.fix(raw)
        self.assertEqual(raw_out, raw)
        self.assertIn("Thevenin theorem", corr_out)
        self.assertTrue(len(changes) > 0)

    def test_phonetic_fuzzy_fix(self):
        raw = "The shrodinger equation explains quantum states."
        raw_out, corr_out, changes = self.tf.fix(raw)
        self.assertEqual(raw_out, raw)
        # Should fix 'shrodinger equation' phonetically to 'Schrodinger equation'
        self.assertIn("Schrodinger equation", corr_out)

    def test_length_guard_accepts_normal_change(self):
        self.assertTrue(length_guard("thevenin theorem", "Thevenin theorem", 0.40))
        self.assertTrue(length_guard("solve the shrodinger equation", "solve the Schrodinger equation", 0.40))

    def test_length_guard_rejects_excessive_expansion(self):
        # 10 chars -> 25 chars (+150%)
        self.assertFalse(length_guard("short text", "extremely long hallucinated replacement", 0.40))

    def test_length_guard_rejects_excessive_shrinkage(self):
        # 40 chars -> 10 chars (-75%)
        self.assertFalse(length_guard("this is a relatively long sentence here.", "too short", 0.40))

    def test_raw_and_corrected_kept_separately(self):
        raw = "Calculate the eigenvalue of the matrix."
        raw_out, corr_out, _ = self.tf.fix(raw)
        self.assertEqual(raw_out, raw)
        self.assertIsInstance(corr_out, str)

    def test_deterministic_term_fixture_accuracy_before_and_after(self):
        cases = [
            ("The shrodinger equation describes the state.", ["Schrodinger equation"]),
            ("The CPU uses cash memory.", ["Cache Memory"]),
            ("The round robbin policy schedules processes.", ["Round Robin"]),
            ("The a p i returns a response.", ["API"]),
        ]
        before = after = 0
        for raw, terms in cases:
            fixer = TermFixer(terms=terms, fuzzy=True, include_builtin=False)
            _, corrected, _ = fixer.fix_with_details(raw)
            expected = terms[0]
            pattern = re.compile(r"(?<!\w)" + re.escape(expected) + r"(?!\w)", re.IGNORECASE)
            before += bool(pattern.search(raw))
            after += bool(pattern.search(corrected))
        assert before == 0
        assert after == len(cases) == 4

    def test_spoken_acronym_correction_requires_exact_letter_sequence(self):
        fixer = TermFixer(["API"], include_builtin=False)
        assert fixer.fix("Use the a p i endpoint.")[1] == "Use the API endpoint."
        assert fixer.fix("The application programming interface changed.")[1] == (
            "The application programming interface changed."
        )


if __name__ == "__main__":
    unittest.main()
