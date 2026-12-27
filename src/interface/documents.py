"""One document outside the page: its pages as pictures, the computer's own viewer, its folder in the file manager.

Every path comes from the index, by an identifier (Index.file); nothing is written beside a document.
"""
import os
from pathlib import Path
import secrets
import subprocess
import threading

from interface import window

SIDE = 1018                             # pixels, the longer side, however long the page is: twice the card's picture for a sheet of paper
_two = threading.Semaphore(2)           # pictures made at the same time, at most

# The option that gives a viewer its page, by the name of its desktop file.
VIEWERS = {'evince': ('evince', '--page-index={}'), 'papers': ('papers', '--page-index={}'), 'okular': ('okular', '--page={}'),
           'xreader': ('xreader', '--page-index={}'), 'atril': ('atril', '--page-index={}')}


def picture(document, ident, page, place):
    """The page as a JPEG, made once and kept in `place`, with the date of the document: another date and it is made again. None when Poppler makes nothing of it."""
    kept = Path(place) / f'{ident}-{page}.jpg'

    def right():
        try:
            return kept.stat().st_mtime_ns // 1000 == date
        except OSError:
            return False
    try:
        date = document.stat().st_mtime_ns // 1000
    except OSError:
        return None
    if right():
        return kept
    with _two:
        if right():
            return kept
        beside = kept.with_name(f'.{kept.stem}-{secrets.token_hex(4)}')
        made = beside.with_name(beside.name + '.jpg')
        try:
            kept.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-singlefile', '-cropbox', '-jpeg', '-scale-to', str(SIDE),
                            str(document), str(beside)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30, check=True)
            os.utime(made, ns=(date * 1000, date * 1000))
            os.replace(made, kept)
        except (OSError, subprocess.SubprocessError):
            return None
        finally:
            made.unlink(missing_ok=True)
    return kept


def _start(*command):
    subprocess.Popen(command, env=window.environment(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def _said(*command):
    """What a short command answers; empty when it fails."""
    try:
        return subprocess.run(command, env=window.environment(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
                              check=True).stdout.strip() or 'done'
    except (OSError, subprocess.SubprocessError):
        return ''


def viewer(path, page, default=None):
    """The command that opens this page in the computer's viewer; without the page when that viewer is not one we know."""
    named = (default if default is not None else _said('xdg-mime', 'query', 'default', 'application/pdf')).lower()
    for name, (program, option) in VIEWERS.items():
        if name in named:
            return [program, option.format(page), str(path)]
    return ['xdg-open', str(path)]


def show(path, page):
    if os.name == 'nt':
        os.startfile(path)              # no page: Windows does not pass one
    else:
        _start(*viewer(path, page))


def browse(url):
    """A page of the Internet in the computer's own browser."""
    if os.name == 'nt':
        os.startfile(url)
    else:
        _start('xdg-open', url)


def reveal(path):
    """The file manager on the document, or at least on its folder."""
    if os.name == 'nt':
        subprocess.Popen(['explorer', f'/select,{path}'])
    elif not _said('dbus-send', '--session', '--print-reply', '--dest=org.freedesktop.FileManager1', '/org/freedesktop/FileManager1',
                   'org.freedesktop.FileManager1.ShowItems', f'array:string:{path.as_uri()}', 'string:'):
        _start('xdg-open', str(path.parent))
