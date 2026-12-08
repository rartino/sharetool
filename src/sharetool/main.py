#!/usr/bin/env python3
#
# sharetool: tray utility for converting clipboard content between formats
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

import os
import signal
import sys

# Use X11 (xWayland under Wayland): a Wayland client may only read the
# clipboard while it has keyboard focus, which a tray app never has.
os.environ['GDK_BACKEND'] = 'x11'

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import GLib, Gtk, Gdk

try:
    gi.require_version('AppIndicator3', '0.1')
    from gi.repository import AppIndicator3
except (ValueError, ImportError):
    gi.require_version('AyatanaAppIndicator3', '0.1')
    from gi.repository import AyatanaAppIndicator3 as AppIndicator3

try:
    gi.require_version('Notify', '0.7')
    from gi.repository import Notify
except (ValueError, ImportError):
    Notify = None

from .convert import CONVERSIONS, convert, decode

APP_ID = 'sharetool'

# X selection targets to offer for each MIME type a conversion produces.
TARGETS = {
    'text/plain': ('UTF8_STRING', 'text/plain;charset=utf-8', 'text/plain',
                   'STRING', 'TEXT', 'COMPOUND_TEXT'),
    'text/rtf': ('text/rtf', 'application/rtf', 'text/richtext'),
}

indicator = None
owner = None     # invisible widget that owns the clipboard after a conversion
published = []   # (mime type, content), indexed by target info


def notify(summary, body=''):
    print(f'{summary}: {body}' if body else summary, flush=True)
    if Notify is not None:
        try:
            if not Notify.is_initted():
                Notify.init(APP_ID)
            Notify.Notification.new(summary, body, 'edit-paste').show()
        except GLib.Error as e:
            print(f'Notification failed: {e}', file=sys.stderr)


def get_clipboard(*mime_types):
    """Clipboard content of the first offered of mime_types, or None."""
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    for mime in mime_types:
        if mime == 'text/plain':
            text = clipboard.wait_for_text()
            if text is not None:
                return text
            continue
        selection = clipboard.wait_for_contents(Gdk.Atom.intern(mime, False))
        if selection is not None and selection.get_length() > 0:
            return decode(selection.get_data())
    return None


def set_clipboard(result):
    """Take ownership of the clipboard, offering {mime type: content}."""
    Gtk.selection_clear_targets(owner, Gdk.SELECTION_CLIPBOARD)
    published.clear()
    for mime, content in result.items():
        for target in TARGETS.get(mime, (mime,)):
            Gtk.selection_add_target(owner, Gdk.SELECTION_CLIPBOARD,
                                     Gdk.Atom.intern(target, False), len(published))
            published.append((mime, content))
    Gtk.selection_owner_set(owner, Gdk.SELECTION_CLIPBOARD, Gdk.CURRENT_TIME)


def on_selection_get(widget, selection, info, time):
    mime, content = published[info]
    if mime == 'text/plain':
        selection.set_text(content, -1)
    else:
        selection.set(selection.get_target(), 8, content.encode('utf-8'))


def on_convert(source, label, conv_source, conv_target):
    try:
        result = convert(conv_source, conv_target, get_clipboard)
    except Exception as e:
        notify(f'{label} failed', str(e))
        return
    set_clipboard(result)
    notify(f'{label}: done', 'The clipboard now holds ' + ' and '.join(result))


def build_menu():
    menu = Gtk.Menu()

    for label, conv_source, conv_target in CONVERSIONS:
        item = Gtk.MenuItem(label=label)
        item.connect('activate', on_convert, label, conv_source, conv_target)
        menu.append(item)

    menu.append(Gtk.SeparatorMenuItem())

    quit_item = Gtk.MenuItem(label='Quit')
    quit_item.connect('activate', lambda source: Gtk.main_quit())
    menu.append(quit_item)

    menu.show_all()
    return menu


def create_tray_icon():
    global indicator

    indicator = AppIndicator3.Indicator.new(
        APP_ID,
        'edit-paste',
        AppIndicator3.IndicatorCategory.APPLICATION_STATUS
    )
    indicator.set_title('sharetool')
    indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
    indicator.set_menu(build_menu())


def create_owner():
    global owner

    owner = Gtk.Invisible()
    owner.connect('selection-get', on_selection_get)


def main(args):
    create_owner()
    create_tray_icon()

    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)

    Gtk.main()
    return 0
