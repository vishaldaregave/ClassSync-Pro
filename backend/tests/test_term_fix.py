# -*- coding: utf-8 -*-
"""Unit tests for Indian syllabus term correction and length guard."""

import unittest
import sys
import os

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


if __name__ == "__main__":
    unittest.main()
