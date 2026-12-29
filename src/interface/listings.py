"""The list of the whole library, written for the user, and what a folder or a disk holds that the library, or another folder, has not (library/listing.py): one at a time, in a thread, with how far it is.

The last list stays in private/list.json: the next one reads only what has changed since. What the user exports goes to their Downloads, under a name that no file has.
"""
from datetime import datetime
from pathlib import Path
import threading
import traceback

from library import listing

from . import places

LINES = 2000                            # folders of a comparison shown at once; all are in the file written


class Refused(Exception):
    """What cannot be done, in one sentence for the page."""


class Listings:
    def __init__(self, private, folders):
        """`folders`(): those of the library, as they are chosen now."""
        self.file, self.folders = Path(private) / 'list.json', folders
        self.lock, self.stop, self.thread = threading.Lock(), threading.Event(), None
        self.compared, self.written = None, []
        self.now = self._blank(None)

    @staticmethod
    def _blank(what):
        return {'running': what is not None, 'what': what, 'stage': None, 'done': 0, 'total': 0, 'report': None, 'error': None}

    def whole(self):
        """(the folder that holds the whole library, what is listed of it)"""
        folders = self.folders()
        if not folders:
            raise listing.Missing('No folder is chosen in the application')
        return listing.whole(folders)

    def told(self):
        return {'now': self.now, 'folder': str(self.whole()[0]) if self.folders() else '', 'to': str(places.exports())}

    def begin(self, what, folder=None, disk=None):
        """`export`: the list of the whole library, or of `folder`; `compare`: what `disk` holds that it has not."""
        with self.lock:
            if self.now['running']:
                raise Refused('One at a time: another window makes a list')
            self.stop, self.now = threading.Event(), self._blank(what)
            self.thread = threading.Thread(target=self._run, args=(what, folder, disk, self.now, self.stop.is_set), name='listing', daemon=True)
            self.thread.start()

    def _run(self, what, folder, disk, now, stop):
        def told(stage, done, total):
            now.update(stage=stage, done=done, total=total)
        try:
            now['report'] = self.export(folder, told, None, stop) if what == 'export' else self.compare(disk, folder, told, stop)
        except listing.Stopped:
            pass
        except listing.Missing as reason:
            now['error'] = str(reason)
        except OSError as error:
            now['error'] = f'{error.filename or ""} cannot be written ({error.strerror})'.strip()
        except Exception as error:      # said to the page, its trace to the console
            traceback.print_exc()
            now['error'] = f'An error of the program ({type(error).__name__}): please report it'
        now['running'] = False

    def _made(self, told, stop):
        """The list of the whole library as it is now, kept for the next one."""
        made = listing.make(*self.whole(), listing.kept(self.file), told, stop)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        listing.write(listing.packed(made), self.file, over=True)
        return made

    def export(self, folder, told, to=None, stop=lambda: False):
        """The list of the whole library, or of `folder`, written in `to`, or in the Downloads."""
        made = listing.make(folder, None, listing.kept(self.file), told, stop) if folder else self._made(told, stop)
        self._write('library', {'.json': listing.packed(made), '.txt': listing.tree(made)}, to)
        return {'folder': made['folder'], 'files': made['files'], 'folders': len(made['folders']), 'size': made['size'], 'unread': len(made['closed']) + sum('why' in f for f in made['list']),
                'written': [str(p) for p in self.written]}

    def compare(self, disk, folder, told, stop=lambda: False):
        """What this disk holds that the whole library, or `folder`, has not. The library is listed again first: what came since is in it. Of another folder, only what may be on the disk is read."""
        listing.distinct(disk, [folder] if folder else self.whole()[1])
        beside = listing.make(folder, None, listing.kept(self.file), told, stop, listing.sizes(disk, stop)) if folder else self._made(told, stop)
        self.compared = made = listing.compare(beside, disk, lambda stage, done, total: told(f'disk-{stage}', done, total), stop)
        return {'disk': made['disk'], 'folder': made['folder'], 'counts': made['counts'], 'folders': made['folders'][:LINES], 'more': max(0, len(made['folders']) - LINES)}

    def _write(self, name, texts, to=None):
        """These texts in the Downloads, or in `to`: one name and one date."""
        stem = (to or places.exports()) / f'{name}-{datetime.now():%Y-%m-%d-%H%M%S}'
        self.written = []
        for ending, text in texts.items():
            listing.write(text, stem.with_name(stem.name + ending))
            self.written.append(stem.with_name(stem.name + ending))

    def save(self):
        """The last comparison, whole, in two files: to be read, and for a program."""
        if self.compared is None:
            raise Refused('Compare a disk first')
        try:
            self._write('comparison', {'.txt': listing.told(self.compared), '.json': listing.packed(self.compared)})
        except OSError as error:
            raise Refused(f'{places.exports()} cannot be written ({error.strerror})') from None
        return [str(p) for p in self.written]

    def halt(self, seconds=0):
        self.stop.set()
        if self.thread is not None and seconds:
            self.thread.join(seconds)
