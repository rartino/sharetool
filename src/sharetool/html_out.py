#
# sharetool HTML writer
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
"""Blocks -> an HTML fragment, as browsers put on and take from the clipboard."""

import re
from html import escape

from .doc import BOLD, ITALIC, STRIKE, plain, split_lines, nest

TAGS = {BOLD: 'strong', ITALIC: 'em', STRIKE: 'del'}


def _open(flag):
    if isinstance(flag, tuple):
        return '<a href="%s">' % escape(flag[1])
    return '<%s>' % TAGS[flag]


def _close(flag):
    return '</a>' if isinstance(flag, tuple) else '</%s>' % TAGS[flag]


def _leaf(s, code):
    s = escape(s, quote=False)
    return '<code>%s</code>' % s if code else s


def render_inline(text):
    return '<br>\n'.join(nest(line, _open, _close, _leaf) for line in split_lines(text))


def write_html(blocks):
    """Blocks -> HTML."""
    out = ['<meta charset="utf-8">']
    lists = []  # tags of the open lists; each has an open <li>

    def close_lists(depth):
        while len(lists) > depth:
            out[-1] += '</li></%s>' % lists.pop()

    for block in blocks:
        if block.kind != 'item':
            close_lists(0)
        if block.kind == 'heading':
            out.append('<h%d>%s</h%d>' % (block.level, render_inline(block.text), block.level))
        elif block.kind == 'code':
            lang = re.match(r'[\w+#.-]*', block.marker).group(0)
            attr = ' class="language-%s"' % lang if lang else ''
            out.append('<pre><code%s>%s</code></pre>' % (attr, escape(plain(block.text), quote=False)))
        elif block.kind == 'item':
            tag = 'ul' if block.marker == '-' else 'ol'
            close_lists(block.level + 1)
            if len(lists) == block.level + 1:
                if lists[-1] == tag:
                    out[-1] += '</li>'
                else:
                    close_lists(block.level)
            while len(lists) < block.level + 1:
                start = int(block.marker[:-1]) if tag == 'ol' else 1
                out.append('<%s%s>' % (tag, ' start="%d"' % start if start != 1 else ''))
                lists.append(tag)
            out.append('<li>' + render_inline(block.text))
        else:
            out.append('<p>%s</p>' % render_inline(block.text))
    close_lists(0)
    return '\n'.join(out)
