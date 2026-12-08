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

from .convert import CONVERSIONS, decode_html

APP_ID = 'sharetool'
HTML_TARGET = Gdk.Atom.intern('text/html', False)

indicator = None


def notify(summary, body=''):
    print(f'{summary}: {body}' if body else summary, flush=True)
    if Notify is not None:
        try:
            if not Notify.is_initted():
                Notify.init(APP_ID)
            Notify.Notification.new(summary, body, 'edit-paste').show()
        except GLib.Error as e:
            print(f'Notification failed: {e}', file=sys.stderr)


def read_clipboard(clipboard):
    """Return (html, text) from the clipboard; each is None if not offered."""
    html = None
    selection = clipboard.wait_for_contents(HTML_TARGET)
    if selection is not None and selection.get_length() > 0:
        html = decode_html(selection.get_data())
    return html, clipboard.wait_for_text()


def on_convert(source, label, func):
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    try:
        result = func(*read_clipboard(clipboard))
    except Exception as e:
        notify(f'{label} failed', str(e))
        return
    clipboard.set_text(result, -1)
    clipboard.store()
    lines = result.count('\n') + 1
    notify(f'{label}: done', f'{len(result)} characters, {lines} lines now on the clipboard')


def build_menu():
    menu = Gtk.Menu()

    for label, func in CONVERSIONS:
        item = Gtk.MenuItem(label=label)
        item.connect('activate', on_convert, label, func)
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


def main(args):
    create_tray_icon()

    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)

    Gtk.main()
    return 0
