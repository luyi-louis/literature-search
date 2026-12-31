"""What the user chose, private/settings.json (BIB_PRIVATE moves the folder): the folders of the library, the top folders left out, the
starred documents, the .bib files of the user (read, never written), the folder of the PDFs that are fetched, the services not asked, the duplicates left as they are,
the command that reads the scans (library/scans.py), which is written there by hand or by ./literature-search.sh reader.

The file is written whole beside its place, then put in it in one move. One that cannot be read is renamed
settings.broken-<date>.json, never overwritten, and `note` says it.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import threading

from library import duplicates

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = 'bibliography/settings/1'


class SettingsError(Exception):
    """What could not be kept, in one sentence for the page."""


def private_folder(environ=os.environ):
    named = (environ.get('BIB_PRIVATE') or '').strip()
    return Path(named) if named else ROOT / 'private'


def library_folder(environ=os.environ):
    """The first folder of the library before the user chooses one: none, but for BIB_LIBRARY."""
    named = (environ.get('BIB_LIBRARY') or '').strip()
    return Path(named) if named else None


def _texts(value):
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _path(value):
    return Path(value) if isinstance(value, str) and value else None


class Settings:
    def __init__(self, place, library):
        self.path, self.note, self._lock = Path(place) / 'settings.json', None, threading.RLock()
        self.library = Path(library) if library else None
        self.others, self.left_out, self.starred, self.references, self.not_asked, self.kept, self.reader, self.downloads = [], [], [], [], [], [], [], None
        vars(self).update(self._known())

    def _read(self):
        try:
            kept = json.loads(self.path.read_bytes().decode('utf-8'))
            if isinstance(kept, dict) and kept.get('schema') == SCHEMA:
                return kept
        except FileNotFoundError:
            return {}
        except OSError as error:
            self.note = f'{self.path.name} cannot be opened ({error.strerror})'
            return {}
        except (ValueError, RecursionError):
            pass
        aside = self.path.with_name(f'settings.broken-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}.json')
        try:
            os.replace(self.path, aside)
            self.note = f'{self.path.name} could not be read: set aside as {aside.name}'
        except OSError as error:
            self.note = f'{self.path.name} cannot be read, nor set aside ({error.strerror})'
        return {}

    def _known(self):
        """What the file says now: another window may have written in it since."""
        kept = self._read()
        return {'library': _path(kept['library']) if 'library' in kept else self.library, 'downloads': _path(kept['downloads']) if 'downloads' in kept else self.downloads,
                'others': [Path(p) for p in _texts(kept['others'])] if 'others' in kept else self.others,
                **{name: _texts(kept[name]) if name in kept else getattr(self, name) for name in ('left_out', 'starred', 'references', 'not_asked', 'kept', 'reader')}}

    def folders(self):
        """Those the user chose, in their order."""
        return [folder for folder in (self.library, *self.others) if folder]

    def change(self, **new):
        """library, others, left_out, starred, references, downloads, not_asked, kept or reader; written on the disk first."""
        with self._lock:
            now = self._known() | new
            beside = self.path.with_name(f'.{self.path.name}.{secrets.token_hex(4)}')
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with open(beside, 'w', encoding='utf-8') as f:
                        json.dump({'schema': SCHEMA, **now}, f, indent=1, default=str)
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(beside, self.path)
                finally:
                    beside.unlink(missing_ok=True)
            except OSError as error:
                raise SettingsError(f'Nothing kept: {self.path.name} cannot be written ({error.strerror})') from None
            self.starred = now['starred']
            for name in new:
                setattr(self, name, now[name])

    def star(self, ident, on):
        with self._lock:
            others = [i for i in self._known()['starred'] if i != ident]
            self.change(starred=others + [ident] if on else others)

    def keep(self, mark, on):
        """The duplicates of this mark stay as they are, or are told again."""
        with self._lock:
            others = [k for k in self._known()['kept'] if duplicates.MARK.fullmatch(k) and not (duplicates.covers(mark, k) if on else duplicates.covers(k, mark))]
            self.change(kept=others + [mark] if on else others)

    def trim(self, spread):
        """After an update: a kept group is what is still there of it, so that a copy which comes later is told. `spread`(ids) → {id: in how many places}."""
        with self._lock:
            kept = [k for k in self._known()['kept'] if duplicates.MARK.fullmatch(k)]
            if kept:
                places = spread({part.split('*')[0] for k in kept for part in k.split(' ')})
                left = [m for m in dict.fromkeys(duplicates.cut(k, places) for k in kept) if m]
                if left != kept:
                    self.change(kept=left)
