# sharetool

Linux desktop tray utility to aid copy-paste from terminal/html to markdown and other formats.

This is a free-standing app developed as part of the desktop helper software for the high-throughput toolkit (*httk*) [https://httk.org](https://httk.org).

sharetool runs in your tray. Its menu lists format conversions; when you pick one, sharetool reads what is on the clipboard, converts it, and puts the result back on the clipboard, ready to paste.

## Conversions

### gterm html → md

Converts text copied from gnome-terminal (or another VTE-based terminal) with **Copy as HTML** into markdown:

* bold, italic and strikethrough become `**bold**`, `*italic*` and `~~strikethrough~~`; words that are styled one by one (as many terminal programs emit them) are merged into one span;
* colored text becomes `` `inline code` `` (this is how e.g. Claude Code renders inline code);
* the indentation common to all lines is removed;
* soft-wrapped lines are joined back into one line per paragraph. List items (`-`, `*`, `•`, `1.`, ...) and table lines drawn with box characters are kept on their own lines.

Terminal output does not record where lines were wrapped, so sharetool guesses: a line break is treated as a wrap when the next line's first word would not have fitted on the line, using the longest selected line as the width. A deliberate line break right after the longest line is therefore joined too.

If the clipboard has no HTML (e.g. you used plain **Copy** / `Ctrl+Shift+C`), the plain text is dedented and unwrapped without any styling.

### gterm html → rtf

The same as above, but the result is put on the clipboard as rich text (`text/rtf`), for pasting into e.g. LibreOffice or other word processors. A plain-text version is put on the clipboard alongside it, for applications that do not accept rich text. (Web browsers on Linux generally do not accept `text/rtf`, so pasting into a web page gives the plain text; use the `→ html` conversions for browsers.)

### md → rtf

Converts markdown text on the clipboard to rich text (`text/rtf`, plus plain text alongside it). The common subset of markdown is supported: headings, paragraphs, nested lists, fenced code blocks, bold, italic, strikethrough, inline code and links. Pipe tables are kept verbatim in monospace.

### md → html

Converts markdown text on the clipboard to HTML (`text/html`, plus plain text alongside it), for pasting formatted text into web pages: web mail, online editors, chat, etc. Supports the same markdown as **md → rtf**.

### rtf → md

Converts rich text on the clipboard (e.g. copied from LibreOffice) to markdown. Bold, italic, strikethrough, links, headings (paragraphs with an outline level) and lists are recognized; text in a monospace font becomes inline code, or a code block when a whole paragraph is monospace.

### rtf → html

Converts rich text on the clipboard to HTML (`text/html`, plus plain text alongside it), for pasting into web pages. Recognizes the same things as **rtf → md**.

## Installation

### Install dependencies

For Ubuntu 24.04:
```
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-appindicator3-0.1 gir1.2-notify-0.7
```
(`gir1.2-notify-0.7` is optional; it gives a desktop notification after each conversion.)

**Your desktop environment must support application tray icons / appindicators**.
The default environment on Ubuntu should support this by default.
If you log into a normal Gnome environment, you may need to enable (or even first install) an extension for this.
In Ubuntu, start the app "Extensions" and find the "Ubuntu AppIndicators" extension and make sure it is enabled.

sharetool uses X11 (xWayland when running under Wayland) for clipboard access, since Wayland only lets the focused window read the clipboard.

### Install
Install from GitHub to a place where you want it, e.g.,:
```
git clone https://github.com/httk/sharetool ~/Tools/sharetool
cd ~/Tools/sharetool
```
If you want to, install it into your desktop environment:
```
mkdir -p ~/.local/share/icons/hicolor/scalable/apps
cp sharetool.svg ~/.local/share/icons/hicolor/scalable/apps/.
cp sharetool.desktop ~/.local/share/applications/.
sed -i "s|^Exec=.*\$|Exec=\"$(pwd -P)/bin/sharetool\" %U|" ~/.local/share/applications/sharetool.desktop
gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor
update-desktop-database ~/.local/share/applications
```
And if you want to, make it autostart when you log in via the xdg autostart feature:
```
mkdir -p ~/.config/autostart
ln -s ~/.local/share/applications/sharetool.desktop ~/.config/autostart/.
```

**Alternative way** to autostart it via a systemd user service (only do either the command above, or this; not both)
```
mkdir -p ~/.config/systemd/user
cp sharetool.service ~/.config/systemd/user
sed -i "s|^ExecStart=.*\$|ExecStart=\"$(pwd -P)/bin/sharetool\" %U|" ~/.config/systemd/user/sharetool.service
systemctl --user daemon-reload
systemctl --user enable sharetool
systemctl --user start sharetool
```

### Update

If you have installed it according to the above instructions, then all that should be needed is to pull the latest changes from GitHub:
```
cd ~/Tools/sharetool
git pull
```
(However: look under "Update" in the newer version to check if there are any additional instructions.)

### Uninstall

If you made it autostart using the xdg autostart feature, this is how you stop it:
```
rm ~/.config/autostart/sharetool.desktop
```

If you made it autostart using a systemd user service, this is how you disable it:
```
systemctl --user disable sharetool
rm ~/.config/systemd/user/sharetool.service
systemctl --user daemon-reload
```

If you installed sharetool into your desktop environment, this is how you undo this:
```
rm ~/.local/share/applications/sharetool.desktop
rm ~/.local/share/icons/hicolor/scalable/apps/sharetool.svg
update-desktop-database ~/.local/share/applications
gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor
```

If you want to remove all traces of it, you can then just remove the folder in which you installed it, e.g.:
```
rm -rf ~/Tools/sharetool
```

## Usage

### Start the app

* If you made it autostart and have logged out and in again, it should already be running in your tray.
* If you added it to your desktop, you can start it through selecting it among your other apps.
* You can of course also just run it manually:
  ```
  ~/Tools/sharetool/bin/sharetool &
  ```

When it is running, you should see its icon (a paste/clipboard icon) in the tray.

### Steps to use

1. In gnome-terminal, select the text, right-click and choose **Copy as HTML**.
2. Click the sharetool tray icon and select the conversion, e.g. **gterm html → md**.
3. Paste.

## Development

Only `src/sharetool/main.py` (the tray icon and clipboard handling) depends on GTK. Each format has a *reader* that turns it into a small document model and/or a *writer* that turns that model into the format:

* `doc.py`: the document model: a list of blocks (paragraph, heading, list item or code block), each holding text where every character carries its style (bold, italic, strikethrough, code, link);
* `gterm.py`: reader for gnome-terminal HTML (and plain terminal text);
* `md.py`: markdown reader and writer (and a plain-text writer);
* `rtf.py`: RTF reader and writer;
* `html_out.py`: HTML writer;
* `convert.py`: the list of conversions shown in the tray menu.

A conversion pairs a source (a function that reads the clipboard formats it needs and returns blocks) with a target (a dict from each MIME type to put on the clipboard to a writer). Adding a new input or output format therefore means writing one reader or writer; adding a conversion between formats that already exist is one line in `CONVERSIONS` in `convert.py`.

Run the tests with:
```
python3 -m unittest discover -s tests
```
