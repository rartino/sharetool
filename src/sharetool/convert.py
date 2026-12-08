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
"""The conversions offered in the tray menu (no GTK here, so this is testable).

A conversion is a source and a target. A source takes get(*mime_types),
which returns the clipboard content of the first of those types that is
offered (as str), or None; it returns a list of doc.Block. A target maps
each MIME type to put on the clipboard to a writer from blocks to str.
"""

from .gterm import read_gterm
from .html_out import write_html
from .md import read_md, write_md, write_text
from .rtf import read_rtf, write_rtf

RTF_TYPES = ('text/rtf', 'application/rtf', 'text/richtext')


def from_gterm(get):
    return read_gterm(get('text/html'), get('text/plain'))


def from_md(get):
    text = get('text/plain')
    if text is None:
        raise ValueError('The clipboard has no text')
    return read_md(text)


def from_rtf(get):
    data = get(*RTF_TYPES)
    if data is None:
        raise ValueError('The clipboard has no RTF')
    return read_rtf(data)


TO_MD = {'text/plain': write_md}
TO_RTF = {'text/rtf': write_rtf, 'text/plain': write_text}
TO_HTML = {'text/html': write_html, 'text/plain': write_text}

# (menu label, source, target), in menu order.
CONVERSIONS = [
    ('gterm html → md', from_gterm, TO_MD),
    ('gterm html → rtf', from_gterm, TO_RTF),
    ('md → rtf', from_md, TO_RTF),
    ('md → html', from_md, TO_HTML),
    ('rtf → md', from_rtf, TO_MD),
    ('rtf → html', from_rtf, TO_HTML),
]


def convert(source, target, get):
    """Run a conversion; returns {mime type: content}."""
    blocks = source(get)
    return {mime: write(blocks) for mime, write in target.items()}


def decode(data):
    """Decode clipboard bytes: UTF-16 (as some apps use for HTML), UTF-8,
    or else Latin-1."""
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16')
    if len(data) > 1 and data[1:2] == b'\x00':
        return data.decode('utf-16-le', errors='replace')
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return data.decode('latin-1')
