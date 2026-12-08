import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))

from sharetool.convert import gterm_html_to_md, decode_html  # noqa: E402


def read(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return f.read()


class TestGtermHtmlToMd(unittest.TestCase):

    def test_example(self):
        self.assertEqual(gterm_html_to_md(read('gterm_example.html'), None),
                         read('gterm_example.md').rstrip('\n'))

    def test_list_items_with_hanging_indent(self):
        html = ('<pre>  - first item that is long enough to\n'
                '    wrap onto a second line\n'
                '  - second\n'
                '  1. numbered\n</pre>')
        self.assertEqual(gterm_html_to_md(html, None),
                         '- first item that is long enough to wrap onto a second line\n'
                         '- second\n'
                         '1. numbered')

    def test_short_lines_keep_hard_breaks(self):
        # The width is estimated from the longest line, so breaks after
        # lines with room left for the next word are kept.
        html = '<pre>  short\n  lines\n  a line that is quite a bit longer than the others\n</pre>'
        self.assertEqual(gterm_html_to_md(html, None),
                         'short\nlines\na line that is quite a bit longer than the others')

    def test_table_lines_not_joined(self):
        html = '<pre>│ a │ b │\n│ c │ d │\n</pre>'
        self.assertEqual(gterm_html_to_md(html, None), '│ a │ b │\n│ c │ d │')

    def test_styles_do_not_bleed_over_plain_words(self):
        html = '<pre><b>bold</b> plain <i>it</i> <font color="#fff">x`y</font>\n</pre>'
        self.assertEqual(gterm_html_to_md(html, None), '**bold** plain *it* ``x`y``')

    def test_entities(self):
        self.assertEqual(gterm_html_to_md('<pre>a &lt;b&gt; &amp; c</pre>', None), 'a <b> & c')

    def test_plain_text_fallback(self):
        self.assertEqual(gterm_html_to_md(None, '    indented\n    text\n'), 'indented text')

    def test_empty_clipboard(self):
        with self.assertRaises(ValueError):
            gterm_html_to_md(None, None)

    def test_decode_utf16(self):
        self.assertEqual(decode_html('<pre>å</pre>'.encode('utf-16')), '<pre>å</pre>')
        self.assertEqual(decode_html('<pre>å</pre>'.encode('utf-8')), '<pre>å</pre>')


if __name__ == '__main__':
    unittest.main()
