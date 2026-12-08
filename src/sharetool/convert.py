#
# sharetool clipboard format conversions
#
# Copyright (C) 2026 Rickard Armiento, httk
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""Pure-Python conversions (no GTK), so they can be tested on their own.

A conversion takes ``(html, text)``: the clipboard's text/html content (or
None if the clipboard has none) and its plain text (or None), and returns the
new clipboard string.
"""

import re
from html.parser import HTMLParser

# Style flags, in the order markers are nested (outermost first). Code must
# be last: markdown is not parsed inside a code span.
BOLD, ITALIC, STRIKE, CODE = 'bold', 'italic', 'strike', 'code'
STYLE_ORDER = (BOLD, ITALIC, STRIKE, CODE)
MARKERS = {BOLD: '**', ITALIC: '*', STRIKE: '~~'}
NOSTYLE = frozenset()

LIST_RE = re.compile(r'\s*(?:[-*+•◦▪‣]|\d+[.)])\s+')
BOX_RE = re.compile(r'[─━│┃┄┅┆┇┈┉┊┋┌┍┎┏┐┑┒┓└┕┖┗┘┙┚┛├┝┞┟┠┡┢┣┤┥┦┧┨┩┪┫┬┭┮┯┰┱┲┳┴┵┶┷┸┹┺┻┼═║╒╓╔╕╖╗╘╙╚╛╜╝╞╟╠╡╢╣╤╥╦╧╨╩╪╫╬╭╮╯╰]')


class _TermHTMLParser(HTMLParser):
    """Turn VTE (gnome-terminal) 'Copy as HTML' output into styled lines.

    VTE emits <pre> with <b>, <i>, <u>, <strike>, <font color=...> and
    <span style="background-color:...">. Foreground color is taken to mean
    inline code (that is how Claude Code and similar tools render it).
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []   # (tag, styles added by that tag)
        self.lines = [[]]  # list of lines; a line is a list of (char, frozenset)

    def _styles_for(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('b', 'strong'):
            return {BOLD}
        if tag in ('i', 'em'):
            return {ITALIC}
        if tag in ('s', 'strike', 'del'):
            return {STRIKE}
        if tag in ('code', 'tt'):
            return {CODE}
        if tag == 'font' and attrs.get('color'):
            return {CODE}
        if tag == 'span' and re.search(r'(^|[;\s])color\s*:', attrs.get('style') or ''):
            return {CODE}
        return set()

    def handle_starttag(self, tag, attrs):
        if tag == 'br':
            self.lines.append([])
            return
        self.stack.append((tag, self._styles_for(tag, attrs)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        style = frozenset().union(*(s for _, s in self.stack))
        for ch in data.replace('\r\n', '\n').replace('\xa0', ' '):
            if ch == '\n':
                self.lines.append([])
            else:
                self.lines[-1].append((ch, style))


def _plain(line):
    return ''.join(ch for ch, _ in line)


def _indent(text):
    return len(text) - len(text.lstrip(' '))


def _dedent(lines):
    """Strip trailing whitespace and remove the indent common to all lines."""
    lines = [line[:len(_plain(line).rstrip())] for line in lines]
    nonblank = [line for line in lines if line]
    if not nonblank:
        return []
    common = min(_indent(_plain(line)) for line in nonblank)
    lines = [line[common:] for line in lines]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _unwrap(lines):
    """Join lines that the terminal (or the program writing to it) soft-wrapped.

    A line break is taken to be a soft wrap when the first word of the next
    line would not have fit on the line, judged against the longest line in
    the selection (a lower bound of the wrap width, so a genuinely wrapped
    line is never mistaken for a hard break). Additionally, a new list item,
    a change of indentation, or box-drawing characters (tables) always break.
    """
    width = max((len(_plain(line)) for line in lines), default=0)
    out = []
    prev_text = None  # last physical line of the block being built
    cont_indent = None  # indent a continuation line of that block must have
    for line in lines:
        text = _plain(line)
        if not text:
            if out and out[-1]:
                out.append([])
            prev_text = None
            continue
        indent = _indent(text)
        item = LIST_RE.match(text)
        first_word = text.split()[0]
        if (prev_text is not None and not item and indent == cont_indent
                and not BOX_RE.search(text) and not BOX_RE.search(prev_text)
                and len(prev_text) + 1 + len(first_word) > width):
            out[-1] = out[-1] + [(' ', NOSTYLE)] + line[indent:]
        else:
            out.append(line)
            cont_indent = item.end() if item else indent
        prev_text = text
    return out


def _to_markdown(line):
    """Render one styled line as markdown."""
    text = _plain(line)
    indent = _indent(text)
    body = line[indent:]

    # Whitespace has no visible style; give it the styles shared by the
    # characters around it, so that e.g. separately bolded words (as many
    # terminal programs emit them) become one bold span.
    styles = [s for _, s in body]
    for i, (ch, _) in enumerate(body):
        if ch == ' ':
            left = next((s for c, s in reversed(body[:i]) if c != ' '), NOSTYLE)
            right = next((s for c, s in body[i + 1:] if c != ' '), NOSTYLE)
            styles[i] = left & right

    runs = []  # (text, styles)
    for (ch, _), style in zip(body, styles):
        if runs and runs[-1][1] == style:
            runs[-1][0].append(ch)
        else:
            runs.append(([ch], style))

    out = [' ' * indent]
    open_ = []  # stack of open emphasis styles
    for chars, style in runs:
        seg = ''.join(chars)
        # Close down to the first open style that no longer applies.
        for i, s in enumerate(open_):
            if s not in style:
                for t in reversed(open_[i:]):
                    out.append(MARKERS[t])
                del open_[i:]
                break
        for s in STYLE_ORDER:
            if s in style and s != CODE and s not in open_:
                out.append(MARKERS[s])
                open_.append(s)
        if CODE in style:
            fence = '`' * (max((len(m) for m in re.findall('`+', seg)), default=0) + 1)
            pad = ' ' if seg.startswith('`') or seg.endswith('`') else ''
            out.append(fence + pad + seg + pad + fence)
        else:
            out.append(seg)
    out.extend(MARKERS[t] for t in reversed(open_))
    return ''.join(out)


def decode_html(data):
    """Decode clipboard text/html bytes (UTF-8, or UTF-16 as some apps use)."""
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16')
    if len(data) > 1 and data[1:2] == b'\x00':
        return data.decode('utf-16-le', errors='replace')
    return data.decode('utf-8', errors='replace')


def gterm_html_to_md(html, text):
    """gnome-terminal 'Copy as HTML' -> markdown, dedented and unwrapped.

    Falls back to the plain text (dedented and unwrapped, no styling) if the
    clipboard has no HTML.
    """
    if html:
        parser = _TermHTMLParser()
        parser.feed(html)
        parser.close()
        lines = parser.lines
    elif text:
        lines = [[(ch, NOSTYLE) for ch in l] for l in text.replace('\r\n', '\n').split('\n')]
    else:
        raise ValueError('The clipboard has no text or HTML')
    return '\n'.join(_to_markdown(line) for line in _unwrap(_dedent(lines)))


# (menu label, function) for each conversion offered in the tray menu.
CONVERSIONS = [
    ('gterm html → md', gterm_html_to_md),
]
