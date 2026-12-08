#
# sharetool document model shared by all readers and writers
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
"""The document model every reader produces and every writer consumes.

A document is a list of Blocks. A block's text is a list of (char, style)
pairs, where style is a frozenset of flags: BOLD, ITALIC, STRIKE, CODE, and
('link', url). A '\\n' in a block's text is a hard line break.
"""

from dataclasses import dataclass

BOLD, ITALIC, STRIKE, CODE = 'bold', 'italic', 'strike', 'code'
NOSTYLE = frozenset()

BULLETS = '-*+•◦▪‣'


@dataclass
class Block:
    text: list
    kind: str = 'para'   # 'para', 'heading', 'item' or 'code'
    level: int = 0       # heading: 1-6; item: nesting depth, 0 = top level
    marker: str = ''     # item: '-' or e.g. '1.'; code: info string (language)
    tight: bool = False  # no blank line / paragraph spacing before this block


def link(url):
    return ('link', url)


def link_url(style):
    return next((f[1] for f in style if isinstance(f, tuple) and f[0] == 'link'), None)


def styled(s, style=NOSTYLE):
    return [(ch, style) for ch in s]


def plain(text):
    return ''.join(ch for ch, _ in text)


def strip(text):
    """Remove leading and trailing whitespace from styled text."""
    s = plain(text)
    start = len(s) - len(s.lstrip())
    return text[start:len(s.rstrip())]


def split_lines(text):
    """Split styled text on hard line breaks."""
    lines = [[]]
    for ch, style in text:
        if ch == '\n':
            lines.append([])
        else:
            lines[-1].append((ch, style))
    return lines


def norm_marker(marker):
    return '-' if marker in BULLETS else marker


def list_level(stack, indent):
    """Nesting level of a list item at this indent; stack tracks open lists."""
    while stack and stack[-1] > indent:
        stack.pop()
    if not stack or stack[-1] < indent:
        stack.append(indent)
    return len(stack) - 1


def settle_spaces(text):
    """Give whitespace the styles shared by the characters around it.

    Whitespace has no visible style, and many programs style words one by
    one; this lets e.g. a run of separately bolded words become one span.
    """
    n = len(text)
    left, right = [NOSTYLE] * n, [NOSTYLE] * n
    prev = NOSTYLE
    for i, (ch, style) in enumerate(text):
        if ch == '\n':
            prev = NOSTYLE
        elif ch in ' \t':
            left[i] = prev
        else:
            prev = style
    prev = NOSTYLE
    for i in range(n - 1, -1, -1):
        ch, style = text[i]
        if ch == '\n':
            prev = NOSTYLE
        elif ch in ' \t':
            right[i] = prev
        else:
            prev = style
    return [(ch, left[i] & right[i]) if ch in ' \t' else (ch, style)
            for i, (ch, style) in enumerate(text)]


def runs(text):
    """Group styled text into [(str, style)] runs of equal style."""
    out = []
    for ch, style in text:
        if out and out[-1][1] == style:
            out[-1][0].append(ch)
        else:
            out.append(([ch], style))
    return [(''.join(chars), style) for chars, style in out]


NEST_ORDER = (BOLD, ITALIC, STRIKE)


def _nest_rank(flag):
    return -1 if isinstance(flag, tuple) else NEST_ORDER.index(flag)


def nest(text, open_, close, leaf):
    """Render styled text as properly nested markup: open_(flag) and
    close(flag) give the markup around a span with that flag, and
    leaf(s, is_code) renders a run of text. Links nest outermost and code
    innermost (it is a leaf), since e.g. markdown is not parsed in code."""
    out, stack = [], []  # stack: open flags
    for seg, style in runs(settle_spaces(text)):
        for k, flag in enumerate(stack):
            if flag not in style:
                out += [close(f) for f in reversed(stack[k:])]
                del stack[k:]
                break
        for flag in sorted(style - set(stack) - {CODE}, key=_nest_rank):
            out.append(open_(flag))
            stack.append(flag)
        out.append(leaf(seg, CODE in style))
    out += [close(f) for f in reversed(stack)]
    return ''.join(out)
