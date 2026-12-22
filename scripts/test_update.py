import unittest
import xml.etree.ElementTree as ET

from scripts.update import conv, levels


class ConverterTests(unittest.TestCase):
    def test_letter_i_with_nested_roman_numerals(self):
        # Structure of § 61.129(h)–(j), including two markers on one line.
        paragraphs = [
            "(h) Heading", "(4) Training", "(i) First", "(A) Detail", "(ii) Second",
            "(i) <i>Permitted credit.</i> (1) Training", "(i) First", "(ii) Second",
            "(2) More training", "(i) First", "(ii) Second", "(j) Heading",
        ]
        self.assertEqual(levels(paragraphs), [0, 1, 2, 3, 2, 0, 2, 2, 1, 2, 2, 0])

    def test_number_after_letter_i_on_separate_line(self):
        self.assertEqual(levels(["(h)", "(i)", "(1)", "(i)", "(ii)"]), [0, 0, 1, 2, 2])

    def test_table_footnotes_stay_in_footer(self):
        footer = ET.fromstring('<TFOOT><TR><TD colspan="5"><sup>1</sup> Note</TD></TR></TFOOT>')
        self.assertEqual(conv(footer), '<tfoot><tr><td colspan="5"><sup>1</sup> Note</td></tr></tfoot>')
