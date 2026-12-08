#
# sharetool reader for gnome-terminal (VTE) 'Copy as HTML' output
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

import re
from html.parser import HTMLParser

from .doc import (Block, BOLD, ITALIC, STRIKE, CODE, NOSTYLE, BULLETS,
                  link, plain, styled, split_lines, norm_marker, list_level)

LIST_RE = re.compile(r'\s*([' + re.escape(BULLETS) + r']|\d+[.)])\s+')
BOX_RE = re.compile(r'[─-╿]')  # box-drawing characters (tables)


class _TermHTMLParser(HTMLParser):
    """Turn VTE HTML into styled text.

    VTE emits <pre> with <b>, <i>, <u>, <strike>, <font color=...> and
    <span style="background-color:...">. Foreground color is taken to mean
    inline code (that is how Claude Code and similar tools render it).
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []  # (tag, styles added by that tag)
        self.text = []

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
        if tag == 'a' and attrs.get('href'):
            return {link(attrs['href'])}
        if tag == 'font' and attrs.get('color'):
            return {CODE}
        if tag == 'span' and re.search(r'(^|[;\s])color\s*:', attrs.get('style') or ''):
            return {CODE}
        return set()

    def handle_starttag(self, tag, attrs):
        if tag == 'br':
            self.text.append(('\n', NOSTYLE))
        else:
            self.stack.append((tag, self._styles_for(tag, attrs)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        style = frozenset().union(*(s for _, s in self.stack))
        self.text += styled(data.replace('\r\n', '\n').replace('\xa0', ' '), style)


def _indent(s):
    return len(s) - len(s.lstrip(' '))


def _dedent(lines):
    """Strip trailing whitespace and remove the indent common to all lines."""
    lines = [line[:len(plain(line).rstrip())] for line in lines]
    nonblank = [line for line in lines if line]
    if not nonblank:
        return []
    common = min(_indent(plain(line)) for line in nonblank)
    return [line[common:] for line in lines]


def _unwrap(lines):
    """Join lines that the terminal (or the program writing to it) soft-wrapped.

    A line break is taken to be a soft wrap when the first word of the next
    line would not have fit on the line, judged against the longest line in
    the selection (a lower bound of the wrap width, so a genuinely wrapped
    line is never mistaken for a hard break). A new list item, a change of
    indentation, or box-drawing characters (tables) always break.
    """
    width = max((len(plain(line)) for line in lines), default=0)
    out = []
    prev = None  # last physical line of the line being built
    cont_indent = None  # indent a continuation of that line must have
    for line in lines:
        s = plain(line)
        if not s:
            out.append([])
            prev = None
            continue
        indent = _indent(s)
        item = LIST_RE.match(s)
        if (prev is not None and not item and indent == cont_indent
                and not BOX_RE.search(s) and not BOX_RE.search(prev)
                and len(prev) + 1 + len(s.split()[0]) > width):
            out[-1] = out[-1] + [(' ', NOSTYLE)] + line[indent:]
        else:
            out.append(line)
            cont_indent = item.end() if item else indent
        prev = s
    return out


def _to_blocks(lines):
    """Blank lines separate blocks; list items become item blocks; other
    consecutive lines stay together, with hard line breaks, in one block."""
    blocks, stack, tight = [], [], False
    for line in lines:
        s = plain(line)
        if not s:
            tight = False
            continue
        item = LIST_RE.match(s)
        if item:
            level = list_level(stack, _indent(s))
            blocks.append(Block(line[item.end():], 'item', level,
                                norm_marker(item.group(1)), tight and bool(blocks)))
        elif tight and blocks[-1].kind == 'para':
            blocks[-1].text += [('\n', NOSTYLE)] + line
        else:
            stack.clear()
            blocks.append(Block(line, 'para', tight=tight and bool(blocks)))
        tight = True
    return blocks


def read_gterm(html, text=None):
    """gnome-terminal 'Copy as HTML' (or, without HTML, its plain text) ->
    blocks, with the common indent removed and soft wraps undone."""
    if html:
        parser = _TermHTMLParser()
        parser.feed(html)
        parser.close()
        content = parser.text
    elif text:
        content = styled(text.replace('\r\n', '\n'))
    else:
        raise ValueError('The clipboard has no text or HTML')
    return _to_blocks(_unwrap(_dedent(split_lines(content))))
