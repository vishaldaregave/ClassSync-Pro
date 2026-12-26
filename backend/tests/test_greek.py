# -*- coding: utf-8 -*-
"""Unit tests for Greek letters and mathematical symbols replacement."""

import unittest
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.normpath(os.path.join(HERE, "..", "service"))
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

import greek


class TestGreekSymbols(unittest.TestCase):
    def test_english_free_symbols(self):
        text = "let alpha and beta be the roots of the equation"
        out, changes = greek.normalize(text)
        self.assertIn("α", out)
        self.assertIn("β", out)
        self.assertNotIn("alpha", out)
        self.assertNotIn("beta", out)

    def test_hindi_free_symbols(self):
        text = "मान लीजिए कि अल्फा और थीटा दो कोण हैं"
        out, changes = greek.normalize(text)
        self.assertIn("α", out)
        self.assertIn("θ", out)

    def test_context_sensitive_pi_protected(self):
        # "I want an apple pie" should NOT turn into π
        text = "I would like to eat an apple pie for dessert."
        out, changes = greek.normalize(text)
        self.assertNotIn("π", out)
        self.assertIn("pie", out)

    def test_context_sensitive_pi_in_math(self):
        # "2 pi r" or "area is pi r squared" SHOULD turn into π
        text = "The circumference is 2 pi r"
        out, changes = greek.normalize(text)
        self.assertIn("2 π r", out)

    def test_capital_greek_letters(self):
        text = "calculate capital delta and capital omega"
        out, changes = greek.normalize(text)
        self.assertIn("Δ", out)
        self.assertIn("Ω", out)

    def test_hindi_capital_symbols(self):
        text = "यहाँ कैपिटल डेल्टा परिवर्तन को दर्शाता है"
        out, changes = greek.normalize(text)
        self.assertIn("Δ", out)


if __name__ == "__main__":
    unittest.main()
