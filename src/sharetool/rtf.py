#
# sharetool RTF reader and writer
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
"""RTF <-> blocks.

Reading maps: bold, italic, strikethrough; text in a monospace font -> code
(a paragraph that is all monospace -> code block); HYPERLINK fields -> links;
paragraphs with an outline level -> headings; paragraphs with list text
(\\listtext or \\pntext, as Word and LibreOffice write it) or that start with
a number or bullet and a tab -> list items.
"""

import re

from .doc import (Block, BOLD, ITALIC, STRIKE, CODE, link, link_url,
                  plain, strip, settle_spaces, runs, list_level)

# ---------------------------------------------------------------- reading

TOKEN_RE = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\(.)|([{}])|[\r\n]+|([^\\{}\r\n]+)",
                      re.DOTALL)
MONO_RE = re.compile(r'mono|courier|consolas|menlo|monaco|code|fixed|typewriter', re.I)
# A list marker written as text: a number, or a bullet symbol, then a tab.
TEXT_MARKER_RE = re.compile(r'(\d+[.)]|[^\w\s]|o)\t')
HYPERLINK_RE = re.compile(r'HYPERLINK\s+(?:\\l\s+)?"([^"]*)"')

SYMBOLS = {'line': '\n', 'tab': '\t', 'cell': '\t', 'emdash': '—', 'endash': '–',
           'bullet': '•', 'lquote': '‘', 'rquote': '’', 'ldblquote': '“',
           'rdblquote': '”', 'emspace': ' ', 'enspace': ' ', 'qmspace': ' '}
ESCAPES = {'~': ' ', '_': '-', '-': '', '\\': '\\', '{': '{', '}': '}'}
PARAGRAPH_ENDS = {'par', 'sect', 'page', 'row'}
SKIPPED = {'colortbl', 'stylesheet', 'info', 'pict', 'object', 'header', 'headerl',
           'headerr', 'headerf', 'footer', 'footerl', 'footerr', 'footerf', 'footnote',
           'listtable', 'listoverridetable', 'revtbl', 'rsidtbl', 'xmlnstbl',
           'themedata', 'colorschememapping', 'latentstyles', 'datastore', 'generator',
           'pgdsctbl', 'filetbl', 'nonshppict', 'shp', 'pn', 'pnseclvl', 'template'}


class _RtfReader:

    def __init__(self):
        self.blocks = []
        self.chars = []   # text of the paragraph being read
        self.marker = ''  # its list text, if any
        self.list_indents = []  # \li of open list levels
        self.fonts = {}   # font number -> [name, monospace family, name complete]
        self.font = None  # font table entry being read
        self.deff = 0
        self.codepage = 'cp1252'
        self.skip = 0     # fallback characters still to skip after \u
        self.high = None  # pending high surrogate from \u
        self.state = dict(bold=False, italic=False, strike=False, font=None,
                          dest=None, star=False, uc=1, li=0, ilvl=None,
                          outline=None, link=None, field=None)
        self.stack = []

    def is_mono(self, font):
        name, mono, _ = self.fonts.get(font if font is not None else self.deff, ('', False, True))
        return mono or bool(MONO_RE.search(name))

    def emit(self, s):
        if self.skip:
            n = min(self.skip, len(s))
            self.skip -= n
            s = s[n:]
        st = self.state
        dest = st['dest']
        if not s or dest == 'skip':
            return
        if dest == 'fonttbl':
            if self.font is not None and not self.font[2]:
                name, end, _ = s.partition(';')
                self.font[0] += name
                self.font[2] = bool(end)
            return
        if dest == 'fldinst':
            st['field']['inst'] += s
            return
        if dest == 'listtext':
            self.marker += s
            return
        style = {f for f in (BOLD, ITALIC, STRIKE) if st[f]}
        if self.is_mono(st['font']):
            style.add(CODE)
        if st['link']:
            style.add(link(st['link']))
        style = frozenset(style)
        self.chars += [(ch, style) for ch in s]

    def end_paragraph(self):
        st, text, marker = self.state, self.chars, self.marker.strip()
        self.chars, self.marker = [], ''
        if not plain(text).strip():
            return
        prev = self.blocks[-1] if self.blocks else None
        if not marker and not TEXT_MARKER_RE.match(plain(strip(text))):
            self.list_indents.clear()
        if all(CODE in style for ch, style in text if not ch.isspace()):
            text = [(ch, style - {CODE}) for ch, style in text]
            text = text[:len(plain(text).rstrip())]
            if prev and prev.kind == 'code':
                prev.text += [('\n', frozenset())] + text
            else:
                self.blocks.append(Block(text, 'code'))
            return
        text = strip(text)
        if not marker:
            m = TEXT_MARKER_RE.match(plain(text))
            if m:
                marker, text = m.group(1), strip(text[m.end():])
        if st['outline'] is not None and st['outline'] < 9:
            if all(BOLD in style for ch, style in text if not ch.isspace()):
                text = [(ch, style - {BOLD}) for ch, style in text]  # headings are bold anyway
            self.blocks.append(Block(text, 'heading', min(st['outline'] + 1, 6)))
        elif marker:
            m = re.match(r'\d+[.)]', marker)
            level = list_level(self.list_indents, st['li'])
            if st['ilvl'] is not None:
                level = st['ilvl']
            tight = bool(prev) and prev.kind == 'item'
            self.blocks.append(Block(text, 'item', level, m.group(0) if m else '-', tight))
        else:
            self.blocks.append(Block(text, 'para'))

    def control(self, word, arg):
        st = self.state
        if st['star']:
            st['star'] = False
            if word != 'fldinst':
                st['dest'] = 'skip'
                return
        if st['dest'] == 'skip':
            return
        num = int(arg) if arg is not None else None
        if st['dest'] == 'fonttbl':
            if word == 'f':
                self.font = self.fonts.setdefault(num, ['', False, False])
            elif word == 'fmodern' and self.font is not None:
                self.font[1] = True
            return
        if word in SYMBOLS:
            self.emit(SYMBOLS[word])
        elif word in PARAGRAPH_ENDS:
            if st['dest'] is None:
                self.end_paragraph()
        elif word in ('b', 'i', 'strike', 'striked'):
            st[{'b': BOLD, 'i': ITALIC}.get(word, STRIKE)] = num != 0
        elif word == 'plain':
            st.update(bold=False, italic=False, strike=False, font=None)
        elif word == 'pard':
            st.update(li=0, ilvl=None, outline=None)
        elif word == 'f':
            st['font'] = num
        elif word == 'deff':
            self.deff = num
        elif word == 'ansicpg':
            self.codepage = 'cp%d' % num
        elif word == 'uc':
            st['uc'] = num
        elif word == 'u':
            n = num % 65536
            self.skip = 0
            if 0xD800 <= n < 0xDC00:  # first half of a UTF-16 surrogate pair
                self.high = n
            elif 0xDC00 <= n < 0xE000 and self.high is not None:
                self.emit(chr(0x10000 + ((self.high - 0xD800) << 10) + (n - 0xDC00)))
                self.high = None
            else:
                self.emit(chr(n))
            self.skip = st['uc']
        elif word == 'li':
            st['li'] = num
        elif word == 'ilvl':
            st['ilvl'] = num
        elif word == 'outlinelevel':
            st['outline'] = num
        elif word in ('listtext', 'pntext'):
            st['dest'] = 'listtext'
        elif word == 'fonttbl':
            st['dest'] = 'fonttbl'
        elif word == 'field':
            st['field'] = {'inst': ''}
        elif word == 'fldinst':
            st['dest'] = 'fldinst' if st['field'] is not None else 'skip'
        elif word == 'fldrslt':
            m = HYPERLINK_RE.search(st['field']['inst']) if st['field'] else None
            if m:
                st['link'] = m.group(1)
        elif word in SKIPPED:
            st['dest'] = 'skip'

    def read(self, data):
        for m in TOKEN_RE.finditer(data):
            word, arg, hexbyte, sym, brace, text = m.groups()
            if brace == '{':
                self.stack.append(self.state)
                self.state = dict(self.state, star=False)
                self.skip = 0
            elif brace == '}':
                if self.stack:
                    self.state = self.stack.pop()
                self.skip = 0
            elif word:
                self.control(word, arg)
            elif self.state['dest'] == 'skip':
                continue
            elif hexbyte:
                self.emit(bytes([int(hexbyte, 16)]).decode(self.codepage, errors='replace'))
            elif sym == '*':
                self.state['star'] = True
            elif sym in ('\n', '\r'):
                self.control('par', None)
            elif sym in ESCAPES:
                self.emit(ESCAPES[sym])
            elif text:
                self.emit(text)
        self.end_paragraph()
        return self.blocks


def read_rtf(data):
    """RTF -> blocks."""
    if not data.lstrip().startswith('{\\rtf'):
        raise ValueError('The clipboard content is not RTF')
    return _RtfReader().read(data)


# ---------------------------------------------------------------- writing

HEADER = ('{\\rtf1\\ansi\\ansicpg1252\\deff0\\uc1\n'
          '{\\fonttbl{\\f0\\fswiss\\fcharset0 Arial;}{\\f1\\fmodern\\fcharset0 Courier New;}}\n'
          '{\\colortbl;\\red5\\green99\\blue193;}\n'
          '\\f0\\fs22\n')
HEADING_SIZES = {1: 36, 2: 30, 3: 26, 4: 24, 5: 22, 6: 22}  # half-points
STYLE_WORDS = ((BOLD, '\\b'), (ITALIC, '\\i'), (STRIKE, '\\strike'), (CODE, '\\f1'))


def escape(s):
    out = []
    for ch in s:
        if ch in '\\{}':
            out.append('\\' + ch)
        elif ch == '\n':
            out.append('\\line ')
        elif ch == '\t':
            out.append('\\tab ')
        elif ord(ch) < 128:
            out.append(ch)
        else:
            # \uN plus a fallback for non-Unicode readers: the cp1252 byte
            # if there is one, else '?'; written in hex, since some readers
            # mishandle a literal fallback character.
            try:
                fallback = ch.encode('cp1252')
            except UnicodeEncodeError:
                fallback = b'?'
            units = ch.encode('utf-16-le')
            for k in range(0, len(units), 2):
                n = int.from_bytes(units[k:k + 2], 'little')
                out.append("\\u%d\\'%02x" % (n - 65536 if n > 32767 else n, fallback[0]))
    return ''.join(out)


def _runs_rtf(text):
    """Styled text -> RTF, with links as HYPERLINK fields."""
    out, url_open = [], None
    for seg, style in runs(settle_spaces(text)):
        url = link_url(style)
        if url != url_open:
            if url_open is not None:
                out.append('}}}')
            if url is not None:
                out.append('{\\field{\\*\\fldinst{HYPERLINK "%s"}}{\\fldrslt{\\ul\\cf1 '
                           % escape(url.replace('"', '%22')))
            url_open = url
        words = ''.join(w for flag, w in STYLE_WORDS if flag in style)
        out.append('{%s %s}' % (words, escape(seg)) if words else escape(seg))
    if url_open is not None:
        out.append('}}}')
    return ''.join(out)


def write_rtf(blocks):
    """Blocks -> RTF."""
    out = [HEADER]
    for k, block in enumerate(blocks):
        props = '\\pard\\sb%d' % (0 if k == 0 or block.tight else 160)
        if block.kind == 'heading':
            props += '\\keepn\\outlinelevel%d\\b\\fs%d' % (block.level - 1, HEADING_SIZES[block.level])
            body = _runs_rtf(block.text)
        elif block.kind == 'item':
            li = 720 * (block.level + 1)
            props += '\\li%d\\fi-360\\tx%d' % (li, li)
            marker = '\u2022' if block.marker == '-' else block.marker
            body = escape(marker) + '\\tab ' + _runs_rtf(block.text)
        elif block.kind == 'code':
            props += '\\f1\\fs20'
            body = escape(plain(block.text))
        else:
            body = _runs_rtf(block.text)
        out.append('{%s %s\\par}\n' % (props, body))
    out.append('}')
    return ''.join(out)
