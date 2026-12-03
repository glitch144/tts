import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.chunker import chunk_text, normalize_text, split_sentences


class ChunkerTests(unittest.TestCase):
    def test_normalizes_whitespace(self):
        self.assertEqual(normalize_text(" a   b \r\n\r\n\r\n c \n "), "a b\n\nc")

    def test_abbreviations_do_not_split(self):
        text = "Dr. Smith met Mr. Jones at 3.5 P.M. They talked about Fig. 2."
        sentences = split_sentences(text)
        self.assertEqual(len(sentences), 2)
        self.assertIn("Dr. Smith", sentences[0])
        self.assertIn("Fig. 2", sentences[1])

    def test_decimal_and_initials(self):
        sentences = split_sentences("J. Doe measured 2.4 units. It worked.")
        self.assertEqual(len(sentences), 2)

    def test_paragraph_pauses(self):
        text = "First paragraph has a sentence. It has another.\n\nSecond paragraph."
        chunks = chunk_text(text, max_chars=320, paragraph_pause=0.4)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(any(c.pause_after == 0.4 for c in chunks))
        self.assertEqual([c.index for c in chunks], list(range(len(chunks))))

    def test_long_sentence_splits(self):
        text = "word " * 300 + "end."
        chunks = chunk_text(text, max_chars=200)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk.text), 280)

    def test_empty(self):
        self.assertEqual(chunk_text("   \n\n  "), [])

    def test_min_chars_tail_merge(self):
        chunks = chunk_text("A. Short tail here that is tiny.\n\nB. Another paragraph.", max_chars=200)
        self.assertTrue(any(c.pause_after > 0 for c in chunks))
        self.assertEqual(chunks[-1].paragraph, 1)


if __name__ == "__main__":
    unittest.main()
