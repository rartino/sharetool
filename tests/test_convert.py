import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))

from sharetool.convert import CONVERSIONS, convert, decode  # noqa: E402
from sharetool.doc import Block, plain, styled  # noqa: E402
from sharetool.gterm import read_gterm  # noqa: E402
from sharetool.md import read_md, write_md, parse_inline, render_inline  # noqa: E402
from sharetool.rtf import read_rtf, write_rtf  # noqa: E402


def read(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return f.read()


def run(label, clipboard):
    """Run the menu conversion `label` on a clipboard given as {mime: str}."""
    source, target = next((s, t) for l, s, t in CONVERSIONS if l == label)
    get = lambda *mimes: next((clipboard[m] for m in mimes if m in clipboard), None)
    return convert(source, target, get)


def gterm_md(html, text=None):
    return write_md(read_gterm(html, text))


def md_roundtrip(s):
    return render_inline(parse_inline(s))


class TestGterm(unittest.TestCase):

    def test_example_to_md(self):
        out = run('gterm html → md', {'text/html': read('gterm_example.html')})
        self.assertEqual(out, {'text/plain': read('gterm_example.md').rstrip('\n')})

    def test_example_to_rtf(self):
        out = run('gterm html → rtf', {'text/html': read('gterm_example.html')})
        self.assertIn('{\\b\\f1 dcat:accessService}', out['text/rtf'])
        self.assertIn("\\u167\\'a7", out['text/rtf'])
        self.assertTrue(out['text/plain'].startswith('Tier 0: accept what'))
        self.assertEqual(write_md(read_rtf(out['text/rtf'])), read('gterm_example.md').rstrip('\n'))

    def test_list_items_with_hanging_indent(self):
        html = ('<pre>  - first item that is long enough to\n'
                '    wrap onto a second line\n'
                '    • nested\n'
                '  1. numbered\n</pre>')
        self.assertEqual(gterm_md(html),
                         '- first item that is long enough to wrap onto a second line\n'
                         '  - nested\n'
                         '1. numbered')

    def test_short_lines_keep_hard_breaks(self):
        # The width is estimated from the longest line, so breaks after
        # lines with room left for the next word are kept.
        html = '<pre>  short\n  lines\n  a line that is quite a bit longer than the others\n</pre>'
        self.assertEqual(gterm_md(html), 'short\nlines\na line that is quite a bit longer than the others')

    def test_table_lines_not_joined(self):
        self.assertEqual(gterm_md('<pre>│ a │ b │\n│ c │ d │\n</pre>'), '│ a │ b │\n│ c │ d │')

    def test_styles_do_not_bleed_over_plain_words(self):
        html = '<pre><b>bold</b> plain <i>it</i> <font color="#fff">x`y</font>\n</pre>'
        self.assertEqual(gterm_md(html), '**bold** plain *it* ``x`y``')

    def test_entities(self):
        self.assertEqual(gterm_md('<pre>a &lt;b&gt; &amp; c</pre>'), 'a <b> & c')

    def test_plain_text_fallback(self):
        out = run('gterm html → md', {'text/plain': '    indented\n    text\n'})
        self.assertEqual(out['text/plain'], 'indented text')

    def test_empty_clipboard(self):
        with self.assertRaises(ValueError):
            run('gterm html → md', {})


class TestMarkdown(unittest.TestCase):

    def test_sample_is_canonical(self):
        sample = read('sample.md').rstrip('\n')
        self.assertEqual(write_md(read_md(sample)), sample)

    def test_inline(self):
        for s in ['**a *b* c**', '***both***', '*a **b***', 'snake_case_name', '2 * 3 * 4',
                  '[a **b**](http://x/y_z)', '~~gone~~', '``a`b``', 'a * b *c*']:
            self.assertEqual(md_roundtrip(s), s)
        self.assertEqual(md_roundtrip('__b__ _i_ \\*lit\\*'), '**b** *i* *lit*')
        self.assertEqual(md_roundtrip('<https://x.org>'), '[https://x.org](https://x.org)')
        self.assertEqual(md_roundtrip('**unclosed'), '**unclosed')

    def test_blocks(self):
        blocks = read_md('Title\n=====\npara\nwrapped  \nbreak\n\n---\n'
                         '| a | b |\n|---|---|\n\n~~~py\nx\n~~~\n* x\n    + y')
        self.assertEqual([(b.kind, b.level, b.marker) for b in blocks],
                         [('heading', 1, ''), ('para', 0, ''), ('code', 0, ''),
                          ('code', 0, 'py'), ('item', 0, '-'), ('item', 1, '-')])
        self.assertEqual(plain(blocks[1].text), 'para wrapped\nbreak')
        self.assertEqual(plain(blocks[2].text), '| a | b |\n|---|---|')


class TestRtf(unittest.TestCase):

    def test_md_rtf_md_roundtrip(self):
        sample = read('sample.md').rstrip('\n')
        rtf = run('md → rtf', {'text/plain': sample})['text/rtf']
        self.assertEqual(run('rtf → md', {'text/rtf': rtf}), {'text/plain': sample})

    def test_reads_pandoc_rtf(self):
        out = run('rtf → md', {'application/rtf': read('sample.pandoc.rtf')})['text/plain']
        # pandoc puts no blank line between a list and the next list.
        self.assertEqual(out, read('sample.md').rstrip('\n'))

    def test_reads_word_style_rtf(self):
        rtf = r'''{\rtf1\ansi\ansicpg1252\deff0\uc1{\fonttbl{\f0\froman Times;}
{\f1\fnil\fcharset0 Liberation Mono{\*\falt Courier};}}
{\*\generator Hand}{\info{\title ignored}}{\stylesheet{\s1 heading 1;}}
\pard\plain\s1\outlinelevel0\b\fs32 Head\par
\pard\plain Caf\'e9 \u%d\'80 {\b bold}{\f1  code }
{\field{\*\fldinst{HYPERLINK \l "x" }}{\fldrslt here}} and {\field{\*\fldinst HYPERLINK "https://a.b/c"}{\fldrslt {\ul link}}}\par
\pard\li720\ilvl0{\listtext\pard\plain \u%d\'95\tab}one\par
\pard\li1440\ilvl1{\listtext\pard\plain 1.\tab}two\par
\pard\plain{\f1 mono line}\par\pard{\f1     indented}\par}''' % (8364, 8226)
        self.assertEqual(write_md(read_rtf(rtf)),
                         '# Head\n\n'
                         'Café € **bold** `code` [here](x) and [link](https://a.b/c)\n\n'
                         '- one\n'
                         '  1. two\n\n'
                         '```\nmono line\n    indented\n```')

    def test_not_rtf(self):
        with self.assertRaises(ValueError):
            run('rtf → md', {'text/rtf': 'hello'})
        with self.assertRaises(ValueError):
            run('rtf → md', {'text/plain': 'hello'})

    def test_escapes(self):
        rtf = write_rtf([Block(styled('a {b} \\ c\tæ 𝄞'))])
        self.assertIn(r'a \{b\} \\ c\tab ', rtf)
        self.assertIn(r"\u%d\'e6 \u%d\'3f\u%d\'3f" % (230, -10188, -8930), rtf)
        self.assertEqual(write_md(read_rtf(rtf)), 'a {b} \\ c\tæ 𝄞')


class TestHtml(unittest.TestCase):

    def test_md_to_html(self):
        out = run('md → html', {'text/plain': read('sample.md')})
        self.assertEqual(out['text/html'], read('sample.html').rstrip('\n'))
        self.assertTrue(out['text/plain'].startswith('Title with code\n\nSome bold,'))

    def test_rtf_to_html(self):
        out = run('rtf → html', {'text/rtf': read('sample.pandoc.rtf')})
        self.assertEqual(out['text/html'], read('sample.html').rstrip('\n'))

    def test_escaping_and_breaks(self):
        html = run('md → html', {'text/plain': '[a<b](http://x/?a=1&b="2")  \nc & `<d>`'})['text/html']
        self.assertEqual(html, '<meta charset="utf-8">\n'
                         '<p><a href="http://x/?a=1&amp;b=&quot;2&quot;">a&lt;b</a><br>\n'
                         'c &amp; <code>&lt;d&gt;</code></p>')

    def test_lists(self):
        html = run('md → html', {'text/plain': '3. three\n4. four\n- bullet\n    - deep\n\npara'})['text/html']
        self.assertEqual(html, '<meta charset="utf-8">\n<ol start="3">\n<li>three</li>\n'
                         '<li>four</li></ol>\n<ul>\n<li>bullet\n<ul>\n<li>deep</li></ul></li></ul>\n'
                         '<p>para</p>')


class TestDecode(unittest.TestCase):

    def test_decode(self):
        self.assertEqual(decode('<pre>å</pre>'.encode('utf-16')), '<pre>å</pre>')
        self.assertEqual(decode('<pre>å</pre>'.encode('utf-8')), '<pre>å</pre>')
        self.assertEqual(decode('å'.encode('latin-1')), 'å')


if __name__ == '__main__':
    unittest.main()
