"""The trash of this computer, that of its file manager (freedesktop.org, Trash specification 1.0): a file is moved there whole, on its own disk, and can be
brought back. Nothing is ever deleted, copied or written over.
"""
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import stat
import sys
from urllib.parse import quote

HERE = os.name == 'posix' and sys.platform != 'darwin'         # a computer whose trash is known here
LONGEST = 255                       # bytes of a name


class NoTrash(Exception):
    """In a sentence for the user."""


@dataclass
class Moved:
    was: str
    now: str
    note: str                       # the .trashinfo beside it


def _device(path):
    return os.lstat(path).st_dev


def _home():
    kept = os.environ.get('XDG_DATA_HOME') or ''
    return os.path.join(kept if os.path.isabs(kept) else os.path.expanduser('~/.local/share'), 'Trash')


def _made(place):
    """A trash that is a folder of the user's own, not a link to elsewhere."""
    for folder in (place, os.path.join(place, 'files'), os.path.join(place, 'info')):
        os.makedirs(folder, 0o700, exist_ok=True)
        if not stat.S_ISDIR(os.lstat(folder).st_mode):
            raise NotADirectoryError(20, 'Not a folder', folder)
    return place


def _trash(path):
    """(the trash of the disk of this file, what the paths written there are relative to)."""
    home, device = _home(), _device(path)
    near = home
    while not os.path.lexists(near):
        near = os.path.dirname(near)
    if os.stat(near).st_dev == device:
        return _made(home), None
    top = os.path.dirname(path)
    while top != os.path.dirname(top) and _device(os.path.dirname(top)) == device:
        top = os.path.dirname(top)
    shared, user = os.path.join(top, '.Trash'), str(os.getuid())
    if os.path.isdir(shared) and not os.path.islink(shared) and os.stat(shared).st_mode & stat.S_ISVTX:
        return _made(os.path.join(shared, user)), top
    return _made(os.path.join(top, f'.Trash-{user}')), top


def _names(name):
    """« a.pdf », « a.2.pdf »…, short enough to have .trashinfo after them."""
    stem, end = os.path.splitext(os.fsencode(name))
    for n in range(1, 10_000):
        tail = (b'.%d' % n if n > 1 else b'') + end[:20]
        yield os.fsdecode(stem[:LONGEST - len('.trashinfo') - len(tail)] + tail)


def put(path):
    """Moves this file to the trash; NoTrash when it cannot be, the file being then where it was."""
    path = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))         # a link goes itself, not what it leads to
    if not HERE:
        raise NoTrash('Only on Linux so far: delete it in its folder')
    try:
        place, top = _trash(path)
        said = quote(os.fsencode(os.path.relpath(path, top) if top else path))
        for name in _names(os.path.basename(path)):
            now, note = os.path.join(place, 'files', name), os.path.join(place, 'info', name + '.trashinfo')
            try:
                with open(note, 'x', encoding='ascii') as f:             # it holds the name
                    f.write(f'[Trash Info]\nPath={said}\nDeletionDate={datetime.now():%Y-%m-%dT%H:%M:%S}\n')
            except FileExistsError:
                continue
            try:
                if os.path.lexists(now):
                    os.unlink(note)
                    continue
                os.rename(path, now)
            except OSError:
                os.unlink(note)
                raise
            return Moved(path, now, note)
        raise NoTrash('The trash has too many files of this name')
    except OSError as error:
        raise NoTrash(f'It could not go to the trash ({error.strerror})') from None


def back(moved):
    """Where it was, unless something else is there now."""
    if os.path.lexists(moved.was):
        raise NoTrash('Another file is in its place now: it stays in the trash')
    if not os.path.lexists(moved.now):
        raise NoTrash('It is no longer in the trash')
    try:
        Path(moved.was).parent.mkdir(parents=True, exist_ok=True)
        os.rename(moved.now, moved.was)
    except OSError as error:
        raise NoTrash(f'It stays in the trash ({error.strerror})') from None
    Path(moved.note).unlink(missing_ok=True)
