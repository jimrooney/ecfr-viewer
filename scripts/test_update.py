import unittest
import xml.etree.ElementTree as ET

from scripts.update import body, conv, levels


class ConverterTests(unittest.TestCase):
    def test_fold_hierarchy_with_inline_markers(self):
        source = ET.fromstring("""
            <SECTION>
                <P>(b) <I>Areas.</I> (1) <I>First:</I> (i) One</P>
                <P>(ii) Two</P><P>(2) Other</P><P>(c) Separate</P>
            </SECTION>""")
        result = ET.fromstring("<section>" + body(source) + "</section>")
        self.assertEqual(["details", "p"], [e.tag for e in result])
        self.assertEqual(result.findtext("details/summary/i"), "Areas.")
        self.assertEqual(result.findtext("details/details/summary/i"), "First:")
        self.assertEqual([p.text for p in result.findall("details/details/p")], ["(i) One", "(ii) Two"])
        self.assertEqual(result.findtext("details/p"), "(2) Other")
        self.assertEqual(result.findtext("p"), "(c) Separate")

    def test_table_folds_with_lead_but_not_citation_or_unrelated_text(self):
        source = ET.fromstring("""
            <SECTION>
                <P>(a) See table.</P><DIV><TABLE><TR><TD>VFR</TD></TR></TABLE></DIV>
                <P>(b) Another rule.</P><P>(1) Detail</P>
                <P>Separate paragraph.</P><CITA>Source</CITA>
            </SECTION>""")
        result = ET.fromstring("<section>" + body(source) + "</section>")
        self.assertEqual(result.findtext("details/div/table/tr/td"), "VFR")
        self.assertEqual([e.tag for e in result], ["details", "details", "p", "p"])
        self.assertEqual(result[1].findtext("p"), "(1) Detail")
        self.assertEqual(result[-1].get("class"), "cita")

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
