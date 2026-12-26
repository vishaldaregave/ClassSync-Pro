# -*- coding: utf-8 -*-
"""Unit tests for highlight and emphasis engine."""

import unittest
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.normpath(os.path.join(HERE, "..", "service"))
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from highlight import Highlighter


class TestHighlighter(unittest.TestCase):
    def setUp(self):
        self.hl = Highlighter({"highlight": {"enabled": True, "key_score": 2}})

    # --- English tests ---
    def test_en_strong_cue(self):
        text = "This topic is definitely on the exam so write it down."
        kind, score, reasons = self.hl.judge(text, 10.0)
        self.assertEqual(kind, "key")
        self.assertGreaterEqual(score, 2)
        self.assertTrue(any("strong_cue" in r for r in reasons))

    def test_en_medium_cue_alone_below_threshold(self):
        text = "Please note that we will finish early today."
        kind, score, reasons = self.hl.judge(text, 15.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 1)

    def test_en_medium_plus_deadline_reaches_threshold(self):
        text = "Please note that the assignment deadline is tomorrow 5pm."
        kind, score, reasons = self.hl.judge(text, 20.0)
        self.assertEqual(kind, "key")
        self.assertEqual(score, 2)
        self.assertTrue(any("medium_cue" in r for r in reasons))
        self.assertTrue(any("deadline" in r for r in reasons))

    def test_en_real_definition(self):
        text = "Electric flux is defined as the measure of the electric field through a surface."
        kind, score, reasons = self.hl.judge(text, 25.0)
        self.assertEqual(kind, "define")
        self.assertGreaterEqual(score, 2)
        self.assertTrue(any("definition" in r for r in reasons))

    def test_en_announcement_alone_not_definition(self):
        text = "First let's look at the definition of momentum."
        kind, score, reasons = self.hl.judge(text, 30.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 0)

    # --- Hindi tests ---
    def test_hi_strong_cue(self):
        text = "यह सवाल परीक्षा में जरूर आएगा इसे अच्छे से समझ लो।"
        kind, score, reasons = self.hl.judge(text, 40.0)
        self.assertEqual(kind, "key")
        self.assertGreaterEqual(score, 2)
        self.assertTrue(any("strong_cue" in r for r in reasons))

    def test_hi_medium_cue_alone_below_threshold(self):
        text = "सभी छात्र इस बात पर ध्यान दें।"
        kind, score, reasons = self.hl.judge(text, 45.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 1)

    def test_hi_real_definition(self):
        text = "विद्युत धारा आवेश के प्रवाह की दर को कहा जाता है।"
        kind, score, reasons = self.hl.judge(text, 50.0)
        self.assertEqual(kind, "define")
        self.assertGreaterEqual(score, 2)
        self.assertTrue(any("definition" in r for r in reasons))

    def test_hi_announcement_alone_not_definition(self):
        text = "अब हम संवेग की परिभाषा पर चर्चा करेंगे।"
        kind, score, reasons = self.hl.judge(text, 55.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 0)

    def test_hi_medium_cue_plus_deadline(self):
        text = "ध्यान दें कि असाइनमेंट जमा करना है कल दोपहर तक।"
        kind, score, reasons = self.hl.judge(text, 60.0)
        self.assertEqual(kind, "key")
        self.assertEqual(score, 2)

    # --- Hinglish tests ---
    def test_hinglish_strong_cue(self):
        text = "Ye theorem exam me pakka aayega sabhi students dhyan se note kar lo."
        kind, score, reasons = self.hl.judge(text, 70.0)
        self.assertEqual(kind, "key")
        self.assertGreaterEqual(score, 2)

    def test_hinglish_medium_cue_alone(self):
        text = "Simple words me dekhein to ye process slow hai."
        kind, score, reasons = self.hl.judge(text, 75.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 1)

    def test_hinglish_real_definition(self):
        text = "Resistance ka matlab hai current ke flow me obstruction."
        kind, score, reasons = self.hl.judge(text, 80.0)
        self.assertEqual(kind, "define")
        self.assertGreaterEqual(score, 2)

    def test_hinglish_announcement_alone(self):
        text = "Pehle definition dekhte hain fir aage chalte hain."
        kind, score, reasons = self.hl.judge(text, 85.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 0)

    def test_hinglish_deadline_plus_medium(self):
        text = "Yaad rakhna kal project submission deadline hai."
        kind, score, reasons = self.hl.judge(text, 90.0)
        self.assertEqual(kind, "key")
        self.assertEqual(score, 2)

    # --- Marathi tests ---
    def test_mr_strong_cue(self):
        text = "हा प्रश्न परीक्षेत नक्की विचारले जाईल त्यामुळे सर्वांनी व्यवस्थित करा."
        kind, score, reasons = self.hl.judge(text, 100.0)
        self.assertEqual(kind, "key")
        self.assertGreaterEqual(score, 2)

    def test_mr_medium_cue_alone(self):
        text = "पुढील मुद्द्यावर सर्व विद्यार्थ्यांनी लक्ष द्या."
        kind, score, reasons = self.hl.judge(text, 105.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 1)

    def test_mr_real_definition(self):
        text = "विद्युत प्रभाराच्या प्रवाहाच्या दराला विद्युत धारा असे म्हटले जाते."
        kind, score, reasons = self.hl.judge(text, 110.0)
        self.assertEqual(kind, "define")
        self.assertGreaterEqual(score, 2)

    def test_mr_announcement_alone(self):
        text = "प्रथम आपण बलाची व्याख्या काय आहे ते पाहू."
        kind, score, reasons = self.hl.judge(text, 115.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 0)

    def test_mr_deadline_plus_medium(self):
        text = "लक्षात ठेवा उद्या स्वाध्याय जमा करा अंतिम मुदत आहे."
        kind, score, reasons = self.hl.judge(text, 120.0)
        self.assertEqual(kind, "key")
        self.assertEqual(score, 2)

    # --- Repetition and Boundary tests ---
    def test_repeated_emphasis_adds_score(self):
        hl = Highlighter({"highlight": {"enabled": True, "key_score": 2}})
        t1 = "Please remember that entropy always increases in an isolated system."
        # First time: medium cue "keep in mind/note" or nothing
        kind1, score1, _ = hl.judge(t1, 10.0)
        # Repeat within 30 seconds
        t2 = "Remember that entropy always increases in an isolated system."
        kind2, score2, reasons2 = hl.judge(t2, 25.0)
        self.assertTrue(any("repeated_emphasis" in r for r in reasons2))

    def test_empty_string_returns_none(self):
        kind, score, reasons = self.hl.judge("", 0.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 0)
        self.assertEqual(reasons, [])

    def test_disabled_highlighter(self):
        hl = Highlighter({"highlight": {"enabled": False}})
        kind, score, reasons = hl.judge("This is definitely on the exam!", 10.0)
        self.assertIsNone(kind)
        self.assertEqual(score, 0)

    def test_announcement_with_real_definition_in_same_sentence(self):
        # Sentence contains announcement and also real definition
        text = "The definition of current is defined as charge per unit time."
        kind, score, reasons = self.hl.judge(text, 130.0)
        self.assertEqual(kind, "define")
        self.assertGreaterEqual(score, 2)


if __name__ == "__main__":
    unittest.main()
