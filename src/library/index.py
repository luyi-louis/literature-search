"""The index of the user's folders of PDFs: one SQLite file in the private folder. The folders themselves are only read.

    index = Index('private', '/the/library', others=['/another/folder'])
    index.update()
    index.search('chromatic dispersion')
"""
from collections import Counter, defaultdict, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
import errno
import hashlib
import os
from pathlib import Path
import queue
import re
import shutil
import sqlite3
import stat
import time
import unicodedata
import zlib

from . import bibtex, duplicates, light, names, naming, pdf, scans, search
from .letters import folded, indexed

try:
    import fcntl
except ImportError:         # Windows
    import msvcrt
    fcntl = None

VERSION = 2                 # of what is kept: another number makes the index again
WORKERS = 2
ARTICLE = 60                # pages, the longest
NOT_READ = re.compile(r'\.|private$|sandbox(?:$|[-_])|to-be-processed-later$|node_modules$')         # beginnings of names

TABLES = '''
CREATE TABLE document (number INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, sha BLOB UNIQUE, size INTEGER, pages INTEGER, state TEXT, reason TEXT, doi TEXT,
    pdf_title TEXT, pdf_authors TEXT, own_title TEXT, own_authors TEXT, own_year INTEGER, sketch BLOB, replaces INTEGER,
    modified TEXT, title TEXT, authors TEXT, venue TEXT, year INTEGER, kind TEXT, places TEXT NOT NULL DEFAULT '');
CREATE TABLE file (path BLOB PRIMARY KEY, size INTEGER, mtime INTEGER, document INTEGER NOT NULL, hidden INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID;
CREATE INDEX file_document ON file (document);
CREATE TABLE page (number INTEGER PRIMARY KEY, text BLOB);
CREATE TABLE word (term TEXT PRIMARY KEY, pages INTEGER) WITHOUT ROWID;
CREATE TABLE compound (joined TEXT, place INTEGER, documents INTEGER, PRIMARY KEY (joined, place)) WITHOUT ROWID;
CREATE TABLE twin (document INTEGER, other INTEGER, PRIMARY KEY (document, other)) WITHOUT ROWID;
CREATE TABLE about (name TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE VIRTUAL TABLE card USING fts5 (title, own_title, authors, own_authors, venue, year, path, doi, content='', contentless_delete=1, tokenize='unicode61 remove_diacritics 2', prefix='1 2 3');
CREATE VIRTUAL TABLE body USING fts5 (text, content='', contentless_delete=1, tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE body_word USING fts5vocab (body, row);
'''
# No index of prefixes on the pages: it doubles the file, and saves 30 ms on a word of two letters.
# The places of a document stand in one text, the best named first, with a zero between them: no name holds one.
# `own_…`: what the document says of itself. `replaces`: the document whose place and identifier this one takes at the end of the update.
# `hidden`: a file of a folder left out; its text stays, so that the folder comes back without being read again.
# `compound`: « back-propagation » is (backpropagation, 4), in so many documents. `twin`: two documents that are perhaps the same.
# A page is numbered from its document: document << 16 | page. One number serves `page` and `body`.
SHIFT = 16
MOST_PAGES = (1 << SHIFT) - 1
LATEST = (1 << 63) - 1                              # nanoseconds: the year 2262


class NoLibrary(Exception):
    """No folder of the library is there, or they hold nothing."""


class Damaged(Exception):
    """The file of the index no longer holds together: the next update makes it again."""


class Busy(Exception):
    """An update runs already."""


class NoPoppler(Exception):
    """The programs that read the PDFs are not installed."""


@dataclass
class Report:
    added: int = 0
    changed: int = 0
    removed: int = 0
    moved: int = 0
    unreadable: int = 0
    no_text: int = 0
    seconds: float = 0.0
    stopped: bool = False


def shown(path):
    """A path in bytes, as text for a page: valid whatever the name of the file."""
    return unicodedata.normalize('NFC', path.decode('utf-8', 'replace'))


def _broken(error):
    return isinstance(error, zlib.error) or getattr(error, 'sqlite_errorcode', 0) & 0xff in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


def _root(path):
    """What a path of the index begins with: nothing in the first folder, « /another/folder// » in another."""
    return path[:path.rfind(b'//') + 2] if b'//' in path else b''


def _own(place):
    """What a place says of its document: in another folder than the first, the name of that folder and what is under it. The folders above it say nothing."""
    root, cut, rest = place.rpartition('//')
    return f'{root.rpartition("/")[2]}/{rest}' if cut else place


def _now(s):
    return s.st_size, min(s.st_mtime_ns, LATEST)


class Index:
    def __init__(self, private_dir, library_dir, left_out=(), others=()):
        self.place, self.library, self.left_out, self.others = Path(private_dir), Path(library_dir) if library_dir else None, left_out, [Path(o) for o in others]
        self._file, self._mark = self.place / 'index.sqlite3', self.place / 'index.damaged'
        self._idle = queue.LifoQueue()
        self.own = bibtex.Own()
        self.registered = lambda doi: None      # what Crossref answered before, set by the server: (kind, fields) or None

    # ------------------------------------------------------------ connections

    def _open(self):
        """(the connection, the version of its tables); None for a file that is no index."""
        db = sqlite3.connect(self._file, timeout=30, isolation_level=None, check_same_thread=False, factory=search.Connection)
        try:
            db.execute('PRAGMA synchronous=NORMAL')
            db.execute('PRAGMA mmap_size=2000000000')
            return db, db.execute('PRAGMA user_version').fetchone()[0]
        except sqlite3.OperationalError:            # locked, disk full: nothing is wrong with the file
            db.close()
            raise
        except sqlite3.DatabaseError:
            db.close()
            return None, None

    @contextmanager
    def _reading(self):
        """A connection for one question, None while there is no index; kept afterwards for the next one, whatever its thread."""
        made = db = None
        try:
            made, db = self._ready()
            yield db
        except (sqlite3.DatabaseError, zlib.error) as error:
            if not _broken(error):
                raise
            db.close() if db else None
            db = None
            self._mark.touch()
            raise Damaged('The index is damaged: it has to be made again.') from error
        finally:
            if db:
                db.execute('ROLLBACK')
                self._idle.put((made, db))

    def _ready(self):
        try:
            made = self._file.stat().st_ino
        except FileNotFoundError:
            return None, None
        try:
            while (kept := self._idle.get_nowait())[0] != made:
                kept[1].close()                     # of a file made again since
            db, version = kept[1], kept[1].execute('PRAGMA user_version').fetchone()[0]
        except queue.Empty:
            db, version = self._open()
        except sqlite3.DatabaseError:               # the file was written over
            kept[1].close()
            raise
        if version != VERSION:                      # the next update makes it again
            db.close() if db else None
            return None, None
        db.execute('BEGIN')                         # one state of the index for the whole question
        return made, db

    def close(self):
        while True:
            try:
                self._idle.get_nowait()[1].close()
            except queue.Empty:
                return

    # ------------------------------------------------------------ questions

    def search(self, query, **choice):
        """kind, folder, years, state, ids, starred, sort, limit, offset: see search.search."""
        start = time.perf_counter()
        with self._reading() as db:
            results = search.search(db, query, **choice)
        results.milliseconds = round((time.perf_counter() - start) * 1000, 1)
        return results

    def document(self, id, query=''):
        with self._reading() as db:
            return search.document(db, id, query) if db else None

    def duplicates(self, query='', *, which=None, kept=()):
        """The documents that are there more than once, in groups: see duplicates.groups."""
        with self._reading() as db:
            return duplicates.groups(db, query, which=which, kept=kept, there=self._there(db))

    def _there(self, db):
        """{number: its places that are files of their own now}, for what may be there twice. A link is the file it leads to; what is on a disk that is away, or was
        deleted since the last update, is no copy: nothing may be deleted because of it."""
        found, places = {}, defaultdict(set)
        for number, path in db.execute("""SELECT document, path FROM file WHERE NOT hidden AND document IN (SELECT document FROM twin UNION
                SELECT document FROM file WHERE NOT hidden GROUP BY document HAVING count(*) > 1) ORDER BY path""") if db else ():
            full = self._at(path)
            try:
                s = os.stat(full)
                one = number, s.st_dev, s.st_ino
                if one not in found or os.path.islink(self._at(found[one])) and not os.path.islink(full):
                    found[one] = path
            except OSError:
                continue
        for (number, *_), path in found.items():
            places[number].add(shown(path))
        return places

    def spread(self, ids):
        """{id: in how many places the index has it}."""
        with self._reading() as db:
            by = {d['id']: len(d['places']) for d in db.documents().values()} if db else {}
        return {id: by[id] for id in ids if id in by}

    def light(self, query, text):
        """Where the words of a query stand in a page as it is printed (light.places), compounds as in the search."""
        with self._reading() as db:
            clauses = search.parse(query)[0]
            return light.places(search._compounds(db, clauses) if db else clauses, text)

    def called(self, which):
        """The identifier of the document that another program calls by its identifier or by its DOI, or None."""
        which = re.sub(r'^(https?://)?(dx\.)?doi\.org/|^doi:\s*', '', which.strip(), flags=re.I)
        with self._reading() as db:
            row = db.execute("SELECT id FROM document WHERE places <> '' AND (id = ? OR lower(doi) = lower(?)) ORDER BY id <> ?", (which, which, which)).fetchone() if db else None
        return row and row[0]

    def reference(self, id):
        """(kind, key, fields) in the one form, and what is to be looked at (bibtex.of); None when unknown. self.own: the .bib files of the user."""
        known = self.document(id)
        if known is None:
            return None
        with self._reading() as db:
            first, second = (db.execute('SELECT text FROM page WHERE number = (SELECT number FROM document WHERE id = ?) << ? | ?', (id, SHIFT, n)).fetchone() for n in (1, 2))
            same = db.execute("SELECT 1 FROM document WHERE authors = ? AND year = ? AND id <> ? AND places <> '' LIMIT 1", (known['authors'], known['year'], id)).fetchone()
        text, second = (zlib.decompress(page[0]).decode() if page and known['reason'] != pdf.SCAN else '' for page in (first, second))       # a volume misread on a picture is worse than none
        entry, notes = bibtex.of(known, text, known['pdf_authors'], self.own, second=second, known=self.registered(known['doi']))
        if same and not self.own.find(known['doi'], known['title']):             # two papers of one author in one year: each says its subject
            entry = (entry[0], bibtex.key(entry[2], taken={entry[1]}), entry[2])
        return entry, notes

    def holds(self, id):
        with self._reading() as db:
            return bool(db and db.execute("SELECT 1 FROM document WHERE id = ? AND places <> ''", (id,)).fetchone())

    def held(self, doi, title, year=None):
        """The identifier of the document that is this paper, by its DOI or by its title, or None."""
        with self._reading() as db:
            if not db:
                return None
            by = db.named()
            for same in (by.get(doi.lower()) if doi else None, by.get(bibtex.flat(title or '') or '-')):
                for id, when in same or ():
                    if not year or not when or abs(year - when) <= 2:
                        return id

    def bibtex(self, id):
        found = self.reference(id)
        return bibtex.write(found[0]) if found else None

    def file(self, id, place=None):
        """The first place of a document that can be opened, or this one of its places, as the index names it; None when there is none."""
        with self._reading() as db:
            rows = db.execute('SELECT path FROM file JOIN document ON document = number WHERE id = ? AND NOT hidden', (id,)).fetchall() if db else []
            places = db.execute('SELECT places FROM document WHERE id = ?', (id,)).fetchone()[0].split('\0') if rows else []
        if place is not None:
            rows = [row for row in rows if shown(row[0]) == place]
        for (path,) in sorted(rows, key=lambda row: places.index(shown(row[0])) if shown(row[0]) in places else len(places)):
            full = Path(os.fsdecode(self._at(path)))
            if full.is_file() and os.access(full, os.R_OK) and self._inside(full):
                return full
        return None

    def unnamed(self, query=''):
        """[(identifier, place, kind, file)] of the files, of the documents that the words find, whose name is not « (2018, Zhang, ACP) Title.pdf », the last arrived first. Left aside: those of a folder that has
        itself such a bracket, « (Bexfield, 2004) A treatise », whose name they complete, and those below a folder that holds a .tex file, which calls its figures by their names."""
        with self._reading() as db:
            rows = db.execute('SELECT number, id, path, kind FROM file JOIN document ON document = number WHERE NOT hidden').fetchall() if db else []
            asked = search.matching(db, query, db.documents()) if db and query.strip() else None
        apart, found = {}, []

        def aside(folder, root):
            """Is this folder, or one above it in the library, one of those?"""
            if folder not in apart:
                try:
                    with os.scandir(self._at(root + folder)) as entries:
                        drawn = any(e.name.lower().endswith(b'.tex') for e in entries)
                except OSError:
                    drawn = False
                above, cut, name = folder.rpartition(b'/')
                apart[folder] = drawn or bool(names.BRACKET.match(names.tidy(shown(name)))) or bool(cut or folder) and aside(above, root)
            return apart[folder]
        by = defaultdict(list)
        for number, id, path, kind in rows:
            if (asked is None or number in asked) and not naming.follows(shown(path).rpartition('/')[2]):
                by[_root(path)].append((id, path, kind))
        for root, some in by.items():
            apart.clear()
            for id, path, kind in some:
                if not aside(path[len(root):].rpartition(b'/')[0], root):
                    try:
                        found.append((os.lstat(self._at(path)).st_ctime_ns, id, shown(path), kind, Path(os.fsdecode(self._at(path)))))
                    except OSError:                         # gone, or named since the last update
                        pass
        return [f[1:] for f in sorted(found, key=lambda f: (-f[0], f[2]))]

    def folders(self):
        return [folder for folder in (self.library, *self.others) if folder]

    def _at(self, path):
        """A path of the index is relative to the first folder; in another one it is whole, « /another/folder//sub/name.pdf »."""
        return os.path.join(os.fsencode(self.library or ''), path)

    def _inside(self, path):
        """A link may lead out of the library: what is there is not of it."""
        return os.path.realpath(path).startswith(tuple(os.path.join(os.path.realpath(folder), '') for folder in self.folders()))

    def leaving(self, folders):
        """How many documents leave the index when these folders alone are kept."""
        kept = {shown(os.fsencode(folder.as_posix())) for folder in folders}
        with self._reading() as db:
            rows = db.execute("SELECT places FROM document WHERE places <> ''").fetchall() if db else []
        first = self.library in folders
        return sum(not any(search.top(p) in kept if '//' in p else first for p in places.split('\0')) for (places,) in rows)

    def overview(self):
        with self._reading() as db:
            rows = db.execute("SELECT kind, places, year, state, pages, size FROM document WHERE places <> ''").fetchall() if db else []
            twins = sum(bool(d['twins']) for d in db.documents().values()) if db else 0
            spare = duplicates.spare(db.documents(), self._there(db)) if db else 0
            updated = db.execute("SELECT value FROM about WHERE name = 'updated'").fetchone() if db else None
        kinds, folders, years = Counter(), Counter(), Counter()
        places = [row[1].split('\0') for row in rows]
        for row, where in zip(rows, places):
            kinds[row[0]] += 1
            years[row[2]] += 1
            folders.update({search.top(p) for p in where})
        states = Counter(row[3] for row in rows)
        return {
            'documents': len(rows), 'files': sum(map(len, places)), 'pages': sum(row[4] or 0 for row in rows), 'size': sum(row[5] or 0 for row in rows),
            'kinds': search.counted(kinds), 'folders': search.counted(folders), 'years': search.dated(years),
            'no_text': states['no_text'], 'unreadable': states['unreadable'], 'several': sum(len(p) > 1 for p in places), 'twins': twins, 'spare': spare,
            'updated': updated[0] if updated else None, 'library': str(self.library or ''),
        }

    # ------------------------------------------------------------ update

    def update(self, progress=None, stop=None):
        start = time.perf_counter()
        progress, stop = progress or (lambda state: None), stop or (lambda: False)
        missing = [program for program in ('pdftotext', 'pdfinfo') if not shutil.which(program)]
        if missing:
            raise NoPoppler(f'Poppler is not installed: {" and ".join(missing)} not found.')
        self.place.mkdir(parents=True, exist_ok=True)
        with open(self.place / 'index.lock', 'w') as lock:
            _alone(lock)
            progress({'stage': 'look', 'done': 0, 'total': 0})
            try:
                seen = self._look()
            except NoLibrary:
                self._leave()
                raise
            for again in (False, True):
                db = None
                try:
                    db = self._prepared(again)
                    gone = self._follow(db)
                    report = self._bring(db, *seen, progress, stop, gone)
                    break
                except sqlite3.DatabaseError as error:
                    if again or not _broken(error):
                        raise
                finally:
                    db.close() if db else None
        report.seconds = round(time.perf_counter() - start, 1)
        return report

    def _follow(self, db):
        """The index follows the folders chosen: the paths kept are relative to the first one, that may be another since; those of a folder taken off leave, even when
        nothing else can be read. Gives how many places each document lost."""
        now = os.fsencode(self.library.as_posix()) if self.library else b''
        kept = db.execute("SELECT value FROM about WHERE name = 'first'").fetchone()
        was = kept[0] if kept else now                         # an index of before: its first folder is the one of now
        moves, lost, roots = [], Counter(), {b''} | {os.fsencode(other.as_posix()) + b'//' for other in self.others}
        if not now and was:
            roots.discard(b'')
        with _transaction(db):
            if was != now:
                for (path,) in db.execute('SELECT path FROM file').fetchall():
                    if b'//' not in path:
                        moves.append((was + b'//' + path, path))
                    elif now and path.startswith(now + b'//'):
                        moves.append((path[len(now) + 2:], path))
                moves.sort(key=lambda m: b'//' in m[1])                     # those of the old first folder make room for those of the new one
                db.executemany('UPDATE file SET path = ? WHERE path = ?', moves)
            touched = {number for path, _ in moves for (number,) in db.execute('SELECT document FROM file WHERE path = ?', (path,))}
            for path, number, hidden in db.execute('SELECT path, document, hidden FROM file').fetchall():
                if _root(path) not in roots:
                    db.execute('DELETE FROM file WHERE path = ?', (path,))
                    lost[number] += not hidden
                    touched.add(number)
            for number in touched:
                self._name(db, number)
            if now or was:
                db.execute("INSERT OR REPLACE INTO about VALUES ('first', ?)", (now,))
        return lost

    def _leave(self):
        """Nothing can be read, but what was taken off leaves all the same."""
        if self._file.exists() and not self._mark.exists():
            db, version = self._open()
            try:
                if version == VERSION and (gone := self._follow(db)):
                    self._finish(db, len(gone))
            except sqlite3.DatabaseError as error:
                if not _broken(error):
                    raise
            finally:
                db.close() if db else None

    def _look(self):
        """{path: (size, mtime)} of every PDF, the paths that could not be looked at, the top folders left out, and what the paths of the folders that are away begin
        with: not there, or without anything in them (a disk not mounted). Paths are bytes: a name may be no text at all."""
        found, closed, aside, away = {}, [], [], set()
        left_out = {unicodedata.normalize('NFC', name) for name in self.left_out}
        folders = [b''] * bool(self.library) + [os.fsencode(other.as_posix()) + b'/' for other in self.others]
        roots, why, mine = {*folders}, 'none is chosen', os.fsencode(self.place.absolute())
        if not self.library:
            away.add(b'')                       # its documents, if there are some, wait for it
        while folders:
            folder = folders.pop()
            try:
                entries = list(os.scandir(self._at(folder)))
            except OSError as error:
                if folder in roots:
                    away.add(folder and folder + b'/')
                    why = f'{os.fsdecode(self._at(folder)).rstrip("/")}, {error.strerror}'
                else:
                    closed.append(folder + b'/')
                continue
            if not entries and folder in roots:
                away.add(folder and folder + b'/')
                why = f'{os.fsdecode(self._at(folder)).rstrip("/")} is empty'
            for entry in entries:
                name, path = shown(entry.name), folder + b'/' + entry.name if folder else entry.name
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if not folder and name in left_out:
                            aside.append(path + b'/')
                        elif not NOT_READ.match(name) and entry.path != mine:
                            folders.append(path)
                    elif name.lower().endswith('.pdf') and not name.startswith('.') and stat.S_ISREG((s := entry.stat()).st_mode):
                        if not entry.is_symlink() or self._inside(os.fsdecode(entry.path)):
                            found[path] = _now(s)
                except OSError as error:
                    if error.errno not in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):         # a link to nothing, or gone meanwhile
                        closed.append(path)
        if not found and not closed and not aside:
            raise NoLibrary(f'The library cannot be read: {why}.' if away - {b''} or b'' in roots & away or not roots else f'No PDF in the library: {", ".join(map(str, self.folders()))}.')
        return found, tuple(closed), tuple(aside), away

    def _prepared(self, again=False):
        """The connection that writes, on tables of this version. What is no index, or a damaged one, is made again: it held nothing that cannot be read again."""
        db, version = (None, None) if again or self._mark.exists() else self._open()
        if db is None:
            for end in ('', '-wal', '-shm'):
                Path(f'{self._file}{end}').unlink(missing_ok=True)
            self._mark.unlink(missing_ok=True)
            db, version = self._open()
        db.execute('PRAGMA journal_mode=WAL')
        if version != VERSION:
            old = ('body_word', 'body', 'card', 'document', 'file', 'page', 'word', 'compound', 'twin', 'about')
            db.executescript('BEGIN;' + ''.join(f'DROP TABLE IF EXISTS {name};' for name in old) + TABLES + f'PRAGMA user_version={VERSION}; COMMIT;')
        return db

    def _bring(self, db, found, closed, aside, away, progress, stop, lost):
        report = Report()
        known = {path: (now, document, hidden) for path, *now, document, hidden in db.execute('SELECT path, size, mtime, document, hidden FROM file')}
        never = {n for (n,) in db.execute('SELECT number FROM document WHERE sha IS NULL')}     # could not be read: tried again
        gone = [p for p in known if p not in found and not p.startswith(closed + aside) and _root(p) not in away]
        hide = [p for p, (_, _, hidden) in known.items() if not hidden and p.startswith(aside)]
        todo = sorted(p for p, now in found.items() if p not in known or known[p][0] != [*now] or known[p][1] in never)
        back = [p for p in found.keys() - set(todo) if known[p][2]]
        left = lost + Counter(known[p][1] for p in gone if not known[p][2])      # places lost by each document
        with _transaction(db):
            db.executemany('DELETE FROM file WHERE path = ?', ((p,) for p in gone))
            db.executemany('UPDATE file SET hidden = NOT hidden WHERE path = ?', ((p,) for p in hide + back))
            for number in {known[p][1] for p in gone + hide + back}:
                self._name(db, number)
        touched, done = len(gone) + len(lost), 0
        report.added = len(back)
        progress({'stage': 'read', 'done': 0, 'total': len(todo)})
        for done, (path, now, sha, reading) in enumerate(self._read_all(db, todo, found, stop), 1):
            _, before, hidden = known.get(path, (None, None, False))
            # A file that was read once and cannot be today keeps what is known of it: it is tried again.
            if now and not (sha is None and reading.reason != 'empty' and before and before not in never):
                with _transaction(db):
                    number = db.execute('SELECT number FROM document WHERE sha = ?', (sha,)).fetchone()
                    if sha is None and before in never:
                        number = before,            # still not read
                        db.execute('UPDATE document SET reason = ? WHERE number = ?', (reading.reason, before))
                    new = number is None
                    number = self._add(db, path, sha, reading, before) if new else number[0]
                    db.execute('INSERT OR REPLACE INTO file VALUES (?, ?, ?, ?, 0)', (path, *now, number))
                    self._name(db, number)
                    if before not in (None, number):
                        self._name(db, before)
                    if not before and left[number]:
                        left[number] -= 1
                        report.moved += 1
                    elif not before or hidden:
                        report.added += 1
                    elif before != number:
                        report.changed += 1
                    touched += new
            progress({'stage': 'read', 'done': done, 'total': len(todo)})
        report.stopped = done < len(todo)
        report.removed = lost.total() + sum(not known[p][2] for p in gone) - report.moved + len(hide)
        if not report.stopped:
            touched += self._read_scans(db)
            self._finish(db, touched)
        report.unreadable, report.no_text = (db.execute("SELECT count(*) FROM document WHERE state = ? AND places <> ''", (s,)).fetchone()[0] for s in ('unreadable', 'no_text'))
        return report

    def _read_all(self, db, todo, found, stop):
        """(path, (size, mtime), SHA-256, Reading) of each file as it is ready; the Reading is None when this content is known. All None for a file that left or
        changed while it was read: the next update sees it as it is."""
        known = {sha for (sha,) in db.execute('SELECT sha FROM document')}
        over, meanwhile = [], (None, None, None)

        def ended():
            return bool(over) or stop()

        def one(path):
            full = self._at(path)
            try:
                with open(full, 'rb') as f:
                    now = _now(os.fstat(f.fileno()))
                    sha = hashlib.file_digest(f, 'sha256').digest()
                    size = f.tell()
            except (FileNotFoundError, NotADirectoryError):
                return path, *meanwhile
            except OSError:
                return path, found[path], None, pdf.Reading('unreadable', 'cannot be opened')
            if not size:
                return path, now, None, pdf.Reading('unreadable', 'empty')
            if sha in known:
                return path, now, sha, None
            try:
                reading = pdf.read(full, ended)
            except pdf.Stopped:
                raise
            except (pdf.Failed, OSError, MemoryError):
                sha, reading = None, pdf.Reading('unreadable', 'the program that reads it failed')
            except Exception as error:              # one odd file does not stop the others
                reading = pdf.Reading('unreadable', f'{type(error).__name__} while reading')
            reading.size = size
            try:
                return path, *((now, sha, reading) if _now(os.stat(full)) == now else meanwhile)
            except OSError:
                return path, *meanwhile

        waiting, running = deque(todo), set()
        with ThreadPoolExecutor(WORKERS) as workers:
            try:
                while (waiting or running) and not stop():
                    while waiting and len(running) < 2 * WORKERS:
                        running.add(workers.submit(one, waiting.popleft()))
                    ready, running = wait(running, timeout=0.2, return_when=FIRST_COMPLETED)
                    for future in ready:
                        known.add(future.result()[2])
                        yield future.result()
            except pdf.Stopped:
                pass
            finally:
                over.append(True)

    def _add(self, db, path, sha, reading, replaces):
        print_of = (sha or hashlib.sha256(path).digest()).hex()
        ids = (print_of[i:i + 12] for i in range(52))
        id = next(i for i in ids if not db.execute('SELECT 1 FROM document WHERE id = ?', (i,)).fetchone())
        row = {'id': id, 'sha': sha, 'size': reading.size, 'pages': reading.count, 'state': reading.state, 'reason': reading.reason, 'doi': reading.doi,
               'pdf_title': reading.title, 'pdf_authors': reading.authors, 'own_title': reading.own_title, 'own_authors': reading.own_authors,
               'own_year': min(reading.years, default=None), 'sketch': reading.sketch or None, 'replaces': replaces}
        number = db.execute(f"INSERT INTO document ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", (*row.values(),)).lastrowid
        self._write(db, number, reading.pages[:MOST_PAGES])
        return number

    def _write(self, db, number, pages):
        texts = [(number << SHIFT | n, text) for n, text in enumerate(pages, 1) if text]
        db.executemany('INSERT INTO page VALUES (?, ?)', ((n, zlib.compress(text.encode())) for n, text in texts))
        db.executemany('INSERT INTO body (rowid, text) VALUES (?, ?)', ((n, indexed(text)) for n, text in texts))
        db.executemany('INSERT INTO compound VALUES (?, ?, 1) ON CONFLICT DO UPDATE SET documents = documents + 1', _compounds(pages))

    def _empty(self, db, number):
        """The text of a document leaves."""
        span = (number << SHIFT, number + 1 << SHIFT)
        pages = [zlib.decompress(text).decode() for (text,) in db.execute('SELECT text FROM page WHERE number >= ? AND number < ?', span)]
        db.executemany('UPDATE compound SET documents = documents - 1 WHERE joined = ? AND place = ?', _compounds(pages))
        for table, key in (('page', 'number'), ('body', 'rowid')):
            db.execute(f'DELETE FROM {table} WHERE {key} >= ? AND {key} < ?', span)

    def _read_scans(self, db):
        """The scans that a program has read since (scans.py): their text comes in. Gives how many."""
        done = 0
        for number, sha, *kept in db.execute("SELECT number, sha, pages, pdf_title, pdf_authors FROM document WHERE state = 'no_text' AND sha IS NOT NULL").fetchall():
            text = scans.kept(self.place, sha.hex())
            reading = text and pdf.scanned(pdf.Reading('no_text', None, kept[0], title=kept[1], authors=kept[2]), text)
            if reading:
                with _transaction(db):
                    self._empty(db, number)
                    self._write(db, number, reading.pages[:MOST_PAGES])
                    db.execute("UPDATE document SET state = ?, reason = ?, own_title = ?, own_authors = ?, sketch = ?, places = '' WHERE number = ?",
                               (reading.state, reading.reason, reading.own_title, reading.own_authors, reading.sketch or None, number))
                    self._name(db, number)
                done += 1
        return done

    def _forget(self, db, number):
        """A document leaves, with all that was kept of it. Its identifier goes to the one that took its place."""
        self._empty(db, number)
        db.execute('DELETE FROM card WHERE rowid = ?', (number,))
        (id,) = db.execute('DELETE FROM document WHERE number = ? RETURNING id', (number,)).fetchone()
        db.execute('UPDATE document SET id = ? WHERE number = (SELECT min(number) FROM document WHERE replaces = ?)', (id, number))

    def _name(self, db, number):
        """What the places of a document say of it; the place that says most comes first."""
        files = db.execute('SELECT path, mtime FROM file WHERE document = ? AND NOT hidden', (number,)).fetchall()
        said = sorted(((names.suggest(_own(shown(path))), shown(path), mtime) for path, mtime in files),
                      key=lambda s: (-sum(v is not None for v in (s[0].title, s[0].authors, s[0].venue, s[0].year)) - (s[0].kind != 'other'), s[1]))
        old = db.execute('SELECT title, authors, venue, year, kind, modified, places FROM document WHERE number = ?', (number,)).fetchone()
        own = db.execute('SELECT own_title, own_authors, own_year, doi, pages FROM document WHERE number = ?', (number,)).fetchone()
        if not said:
            new = (*old[:6], '') if old else None
        else:
            best, path, mtime = said[0]
            # no folder says it: what has a DOI and few pages is an article
            kind = next((s.kind for s, _, _ in said if s.kind != 'other'), 'article' if own[3] and (own[4] or MOST_PAGES) <= ARTICLE else 'other')
            if own[0] and best.title is None and not names.telling(names.stem(path.split('/')[-1])):         # a name that says nothing: the document does
                best = replace(best, title=own[0], authors=best.authors or _first(own[1]), year=best.year or own[2])
            title = best.title or names.tidy(names.stem(path.split('/')[-1])) or names.tidy(path)
            new = (title, best.authors, best.venue, best.year, kind, f'{datetime.fromtimestamp(mtime / 1e9):%Y-%m-%d}',
                   '\0'.join(p for _, p, _ in said))
        if old is None or new == old:
            return
        db.execute('UPDATE document SET title = ?, authors = ?, venue = ?, year = ?, kind = ?, modified = ?, places = ? WHERE number = ?', (*new, number))
        db.execute('DELETE FROM card WHERE rowid = ?', (number,))
        if said:
            card = {'title': title, 'authors': best.authors, 'venue': best.venue, 'year': best.year, 'path': ' '.join(_own(p) for _, p, _ in said)} | {'own_title': own[0], 'own_authors': own[1], 'doi': own[3]}
            db.execute(f"INSERT INTO card (rowid, {', '.join(card)}) VALUES (?{', ?' * len(card)})", (number, *(indexed(v) if isinstance(v, str) else v for v in card.values())))

    def _finish(self, db, touched):
        """Documents without a place leave."""
        with _transaction(db):
            # In their order: after two updates, the first of them stopped, a third document takes the identifier of the first through the second.
            for (number,) in db.execute('SELECT number FROM document WHERE number NOT IN (SELECT document FROM file) ORDER BY number').fetchall():
                self._forget(db, number)
            db.execute('UPDATE document SET replaces = NULL WHERE replaces IS NOT NULL')
            for (number,) in db.execute('SELECT number FROM document').fetchall():
                self._name(db, number)              # the rules of names.py may have changed since
        said = hashlib.sha256(duplicates.RULES.encode())        # all that the pairs are made from: a name may change and no document with it
        for row in db.execute('SELECT number, sha, doi, title, own_title, authors, year, state FROM document ORDER BY number'):
            said.update(repr(row).encode('utf-8', 'surrogatepass'))
        if db.execute("SELECT value FROM about WHERE name = 'duplicates'").fetchone() != (said.hexdigest(),):
            with _transaction(db):
                db.execute('DELETE FROM twin')
                db.executemany('INSERT INTO twin VALUES (?, ?)', duplicates.pairs(db.execute(f"SELECT {', '.join(duplicates.KNOWN)} FROM document").fetchall()))
                db.execute("INSERT OR REPLACE INTO about VALUES ('duplicates', ?)", (said.hexdigest(),))
        if touched:
            with _transaction(db):
                db.execute('DELETE FROM compound WHERE documents < 1')
                db.execute('DELETE FROM word')
                db.execute("INSERT INTO word SELECT term, doc FROM body_word WHERE doc > 2 AND length(term) BETWEEN 4 AND 30 AND term NOT GLOB '*[0-9]*'")
        if touched > 200:
            db.execute("INSERT INTO body (body) VALUES ('optimize')")
        with _transaction(db):
            db.execute("INSERT OR REPLACE INTO about VALUES ('updated', ?)", (f'{datetime.now():%Y-%m-%dT%H:%M:%S}',))
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')


def _first(authors):
    """The family name of the first author of the PDF's own list."""
    first = bibtex.people(re.split(r'[;&]|, (?=\S+ )', authors)[0])[:1] if authors else []
    return first[0].partition(',')[0].strip('{}') or None if first else None


def _compounds(pages):
    """{(« backpropagation », 4)} of « back-propagation »."""
    pairs = {(folded(indexed(a)), folded(indexed(b))) for a, b in pdf.pairs_in(pages)}
    return {(a + b, len(a)) for a, b in pairs}


def _alone(lock):
    """The system frees the lock of a process that dies, a moment later when it was starting another one."""
    for attempt in range(10):
        try:
            return fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB) if fcntl else msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except (BlockingIOError, PermissionError):
            time.sleep(0.05)
    raise Busy('An update runs already.')


@contextmanager
def _transaction(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.execute('COMMIT')
    except BaseException:
        if db.in_transaction:
            db.execute('ROLLBACK')
        raise
