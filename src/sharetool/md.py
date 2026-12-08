#
# sharetool markdown reader and writer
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
"""Markdown <-> blocks. Covers the common subset: ATX and setext headings,
paragraphs, (nested) lists, fenced code, bold, italic, strikethrough,
inline code and links. Pipe tables are kept verbatim as code blocks."""

import re

from .doc import (Block, BOLD, ITALIC, STRIKE, CODE, NOSTYLE, link,
                  plain, styled, split_lines, norm_marker, list_level, nest)

# ---------------------------------------------------------------- reading

FENCE_RE = re.compile(r'( {0,3})(`{3,}|~{3,})\s*([^`]*?)\s*$')
HEADING_RE = re.compile(r' {0,3}(#{1,6})(?:\s+(.*?))??(?:\s+#+)?\s*$')
SETEXT_RE = re.compile(r' {0,3}(=+|-+)\s*$')
RULE_RE = re.compile(r' {0,3}([-*_])(?:\s*\1){2,}\s*$')
ITEM_RE = re.compile(r'(\s*)([-*+]|\d+[.)])(?:\s+|$)')
TABLE_RE = re.compile(r'\s*\|')
LINK_RE = re.compile(r'\[((?:[^\[\]\\]|\\.)*)\]\(\s*<?([^)\s>]*)>?(?:\s+"[^"]*")?\s*\)')
AUTOLINK_RE = re.compile(r'<((?:https?|ftp|mailto):[^\s>]+)>')
ESCAPABLE = set('\\`*_{}[]()#+-.!|~<>"\'')
FLAGS = {'**': BOLD, '__': BOLD, '*': ITALIC, '_': ITALIC, '~~': STRIKE}


def _closing_backticks(s, start, count):
    return re.compile(r'(?<!`)' + '`' * count + r'(?!`)').search(s, start)


def _find_close(s, start, delim):
    """Index of the delimiter closing an emphasis opened just before start."""
    c, j = delim[0], start
    while j < len(s):
        if s[j] == '\\':
            j += 2
            continue
        if s[j] == '`':
            count = len(s[j:]) - len(s[j:].lstrip('`'))
            m = _closing_backticks(s, j + count, count)
            j = m.end() if m else j + count
            continue
        if s[j] != c:
            j += 1
            continue
        count = len(s[j:]) - len(s[j:].lstrip(c))
        # Close at the end of a delimiter run (so '***x***' nests); a single
        # delimiter skips doubled ones, which belong to a nested strong span.
        if len(delim) == 1 and count % 2 == 0:
            j += count
            continue
        if count >= len(delim) and not s[j - 1].isspace():
            end = j + count
            if c != '_' or end >= len(s) or not s[end].isalnum():
                return end - len(delim)
        j += count
    return None


def parse_inline(s, style=NOSTYLE):
    """Markdown inline syntax -> styled text."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s) and s[i + 1] in ESCAPABLE:
            out.append((s[i + 1], style))
            i += 2
            continue
        if c == '`':
            count = len(s[i:]) - len(s[i:].lstrip('`'))
            m = _closing_backticks(s, i + count, count)
            if m:
                code = s[i + count:m.start()]
                if len(code) > 1 and code[0] == code[-1] == ' ' and code.strip():
                    code = code[1:-1]
                out += styled(code, style | {CODE})
                i = m.end()
            else:
                out += styled(s[i:i + count], style)
                i += count
            continue
        m = (LINK_RE.match(s, i) if c == '[' else
             AUTOLINK_RE.match(s, i) if c == '<' else None)
        if m:
            label = parse_inline(m.group(1), style) if c == '[' else styled(m.group(1), style)
            out += [(ch, st | {link(m.group(m.lastindex))}) for ch, st in label]
            i = m.end()
            continue
        if c in '*_~':
            delim = c * 2 if s.startswith(c * 2, i) else c
            after = i + len(delim)
            if (delim in FLAGS and after < len(s) and not s[after].isspace()
                    and (c != '_' or i == 0 or not s[i - 1].isalnum())):
                j = _find_close(s, after, delim)
                if j is not None:
                    out += parse_inline(s[after:j], style | {FLAGS[delim]})
                    i = j + len(delim)
                    continue
            out += styled(delim, style)
            i = after
            continue
        out.append((c, style))
        i += 1
    return out


def _join_raw(lines):
    """Join a block's source lines: soft breaks become spaces; a trailing
    backslash or two spaces is a hard line break."""
    out = []
    for k, line in enumerate(lines):
        s = line.strip()
        if k == len(lines) - 1:
            sep = ''
        elif s.endswith('\\'):
            s, sep = s[:-1], '\n'
        else:
            sep = '\n' if line.endswith('  ') else ' '
        out.append(s + sep)
    return ''.join(out)


def read_md(text):
    """Markdown -> blocks."""
    lines = text.replace('\r\n', '\n').expandtabs(4).split('\n')
    blocks = []  # [Block, raw source lines or None for verbatim blocks]
    stack = []   # indents of open lists
    open_ = None  # entry that continuation lines are added to
    blank = True
    i = 0

    def add(block, raw=None):
        block.tight = not blank and bool(blocks)
        blocks.append([block, raw])
        return blocks[-1]

    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip():
            blank, open_ = True, None
            continue
        if m := FENCE_RE.match(line):
            body = []
            close = re.compile(r' {0,3}' + re.escape(m.group(2)[0]) + '{%d,}\\s*$' % len(m.group(2)))
            while i < len(lines) and not close.match(lines[i]):
                body.append(re.sub('^ {0,%d}' % len(m.group(1)), '', lines[i]))
                i += 1
            i += 1
            add(Block(styled('\n'.join(body)), 'code', marker=m.group(3)))
            open_ = None
        elif open_ and open_[0].kind == 'para' and SETEXT_RE.match(line):
            open_[0].kind, open_[0].level = 'heading', 1 if '=' in line else 2
            open_ = None
        elif m := HEADING_RE.match(line):
            stack.clear()
            add(Block([], 'heading', len(m.group(1))), [m.group(2) or ''])
            open_ = None
        elif RULE_RE.match(line):
            stack.clear()
            blank, open_ = True, None
            continue
        elif TABLE_RE.match(line):
            if open_ and open_[0].kind == 'code':
                open_[0].text += styled('\n' + line.strip())
            else:
                open_ = add(Block(styled(line.strip()), 'code'))
        elif m := ITEM_RE.match(line):
            level = list_level(stack, len(m.group(1)))
            open_ = add(Block([], 'item', level, norm_marker(m.group(2))), [line[m.end():]])
        elif open_ and open_[1] is not None:
            open_[1].append(line)
        else:
            stack.clear()
            open_ = add(Block([], 'para'), [line])
        blank = False

    for block, raw in blocks:
        if raw is not None:
            block.text = parse_inline(_join_raw(raw))
    return [block for block, _ in blocks]


# ---------------------------------------------------------------- writing

MARKS = {BOLD: '**', ITALIC: '*', STRIKE: '~~'}


def _open(flag):
    return '[' if isinstance(flag, tuple) else MARKS[flag]


def _close(flag):
    return '](%s)' % flag[1] if isinstance(flag, tuple) else MARKS[flag]


def _code_span(s, code):
    if not code:
        return s
    fence = '`' * (max(map(len, re.findall('`+', s)), default=0) + 1)
    pad = ' ' if s.startswith('`') or s.endswith('`') else ''
    return fence + pad + s + pad + fence


def render_inline(text):
    """Styled text (one line) -> markdown."""
    s = plain(text)
    indent = len(s) - len(s.lstrip(' '))
    return ' ' * indent + nest(text[indent:], _open, _close, _code_span)


def write_md(blocks, markup=True):
    """Blocks -> markdown; with markup=False, plain text."""
    out, widths = [], []  # widths: indent each open list level adds
    for block in blocks:
        if out:
            out.append('\n' if block.tight else '\n\n')
        render = render_inline if markup else plain
        if block.kind == 'item':
            del widths[block.level:]
            widths += [2] * (block.level - len(widths))
            pad = ' ' * (sum(widths) + len(block.marker) + 1)
            out.append(' ' * sum(widths) + block.marker + ' ')
            out.append(('\n' + pad).join(render(line) for line in split_lines(block.text)))
            widths.append(len(block.marker) + 1)
            continue
        widths = []
        if block.kind == 'code':
            body = plain(block.text)
            if markup:
                fence = '`' * max(3, max(map(len, re.findall('`+', body)), default=0) + 1)
                body = fence + block.marker + '\n' + body + '\n' + fence
            out.append(body)
        elif block.kind == 'heading':
            text = [(' ' if ch == '\n' else ch, st) for ch, st in block.text]
            out.append(('#' * block.level + ' ' if markup else '') + render(text))
        else:
            out.append('\n'.join(render(line) for line in split_lines(block.text)))
    return ''.join(out)


def write_text(blocks):
    """Blocks -> plain text (markdown layout without inline markup)."""
    return write_md(blocks, markup=False)
