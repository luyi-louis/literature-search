#!/usr/bin/env python3
"""Literature Search: its local server and its window. python3 -B src/interface/server.py [--port N] [--no-window]

Listens on 127.0.0.1 only. Serves the page (web/) under a strict content policy and answers it (addresses and shapes:
../CONTRACT.md). Every request must name this host and this port and must not come from another site; a POST must be JSON.
The library is only read, but for a duplicate put in the trash and a document renamed, at the press of the user. What is written (index, settings, pictures of pages) is under private/, the tickets under tickets/, the PDFs that the user
fetches in the folder chosen for them, the lists asked for in the Downloads. A scan goes to the program that the user named to read it, at his press.
The papers to download later are in private/wanted.json; a page of one of them opens in the user's browser, at his press.
Closing the window stops everything.
"""
import argparse
import dataclasses
import datetime
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import sys
import threading
import time
import traceback
import unicodedata
import urllib.parse
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT / 'src'), str(ROOT / 'lib')) if p not in sys.path]

from interface import crossref, documents, listings, places, renaming, scanning, tickets, trash, wanting, window  # noqa: E402
from interface.settings import Settings, SettingsError, library_folder, private_folder  # noqa: E402
from library import bibtex, duplicates, scans, wanted as wants  # noqa: E402
from library.apart import Busy, Index, NoLibrary  # noqa: E402
from library.index import NOT_READ, Damaged  # noqa: E402
from library.search import SORTS  # noqa: E402
from online.gather import Online, Refused  # noqa: E402
from online.net import Failed, checked  # noqa: E402
from online.sources import SOURCES, of_arxiv  # noqa: E402

APP = 'Literature Search'
VERSION = "1.08.0"
HOST, PORT = '127.0.0.1', 8772
WEB = Path(__file__).resolve().parent / 'web'
RECEIVED = {'/favicon.ico': WEB / 'favicon.svg', '/web/suite-shell.css': ROOT / 'lib/charte/suite-shell.css', '/web/suite-shell.js': ROOT / 'lib/charte/suite-shell.js',
            '/ticketing/report.css': tickets.TEMPLATE / 'report.css', '/ticketing/report.js': tickets.TEMPLATE / 'report.js',
            **{f'/web/{name}': ROOT / 'lib/pdfjs' / name for name in ('pdf.min.js', 'pdf.worker.min.js', 'FoxitSymbol.pfb', 'FoxitDingbats.pfb')}}
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
         '.svg': 'image/svg+xml', '.pfb': 'application/octet-stream'}
# No unsafe-eval, ever: this PDF.js would run the code hidden in a font (CVE-2024-4367). A worker obeys the policy of its own answer.
POLICY = ("default-src 'none'; script-src 'self'; worker-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; font-src 'self'; "
          "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# A document is shown alone: it runs nothing, loads nothing, and no page puts it in a frame.
DOCUMENT_POLICY = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
BODY = 1 << 18                          # bytes, the largest request: the text of a page
QUERY = 500                             # characters
MOST = 500                              # documents in one answer
MOST_FOLDERS = 50
LONGEST_WAIT = 10.0                     # s that a question waits for the next service to answer
# Sites that no program may ask: the same words, in the user's browser.
ELSEWHERE = {'scholar': 'https://scholar.google.com/scholar?q=', 'ieee': 'https://ieeexplore.ieee.org/search/searchresult.jsp?queryText=', 'optica': 'https://opg.optica.org/search.cfm?q='}
PIECE = 1 << 18                         # bytes read at once from a document
IDENTIFIER = re.compile(r'[0-9a-f]{12}')
SILENCE = 90.0                          # s without a sign of the page: gone (a browser slows the timers of a hidden page to one a minute)


class Refusal(Exception):
    """What cannot be done as asked, in one sentence for the page."""


class Updates:
    """The index brought up to date in a thread, one at a time. A new one stops the one before and waits for its end."""

    def __init__(self):
        self.lock, self.stop, self.thread = threading.Lock(), threading.Event(), None
        self.done = 0                   # updates ended: the page sees that one ended between two questions
        self.now = self._blank()

    @staticmethod
    def _blank(running=False):
        return {'running': running, 'stage': None, 'done': 0, 'total': 0, 'report': None, 'error': None}

    def running(self):
        return self.now['running']

    def start(self, index, then=lambda: None):
        """`then`: done once the index is up to date."""
        with self.lock:
            self.stop.set()
            before, self.stop = self.thread, threading.Event()
            self.now = now = self._blank(True)
            self.thread = threading.Thread(target=self._run, args=(index, then, self.stop, now, before), name='update', daemon=True)
            self.thread.start()

    def _run(self, index, then, stop, now, before):
        if before is not None:
            before.join()
        try:
            now['report'] = dataclasses.asdict(index.update(now.update, stop.is_set))
            if not now['report']['stopped']:
                then()
        except NoLibrary as error:      # `here` says that it is not there
            now['error'] = str(error) if any(map(here, index.folders())) else None
        except Busy:
            now['error'] = 'Another program is reading the library: look again later'
        except Exception as error:      # said to the page, its trace to the console
            traceback.print_exc()
            now['error'] = unexpected(error)
        self.done += 1
        now['running'] = False

    def halt(self, seconds=0):
        with self.lock:
            self.stop.set()
            thread = self.thread
        if thread is not None and seconds:
            thread.join(seconds)


def here(library):
    """A folder without anything in it is that of a disk which is not mounted."""
    if library is None:
        return False
    try:
        with os.scandir(library) as entries:
            return any(entries)
    except OSError:
        return False


def is_of(file, ident):
    """This file still has the content that this document was read from."""
    try:
        with open(file, 'rb') as f:
            return hashlib.file_digest(f, 'sha256').hexdigest().startswith(ident)
    except (OSError, TypeError):
        return False


def unexpected(error):
    return f'An error of the program ({type(error).__name__}): please report it'


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != 'win32'       # Windows would share the port with whoever holds it
    allow_reuse_port = False

    def __init__(self, port, private=None, library=None, ticket_store=None):
        self.updates, self.seen = Updates(), time.monotonic()       # first: a port that cannot be bound closes the server at once
        super().__init__((HOST, port), Request)
        self.port = self.server_address[1]
        self.private = Path(private if private is not None else private_folder())
        self.settings = Settings(self.private, library if library is not None else library_folder())
        self.crossref = crossref.Crossref(self.private / 'crossref')
        self.index = Index(self.private, None)
        self.aim()
        self.online = Online(self.index.held, self.index.holds)
        self.index.registered = self.crossref.known
        self.wanted, self.dropped = wanting.Wanting(self.private, self.index.held, places.exports, self.downloads, self._brought), {}         # {what the page was told: the papers taken off the list}, for this session
        self.names, self.renamed = renaming.Readings(), {}     # {what the page was told: [(former place, new one)]}, for this session
        self.trashed, self._bin = {}, threading.Lock()         # {what the page was told: the file that went to the trash}, for this session
        self.listings = listings.Listings(self.private, lambda: self.settings.folders())
        self.scans = scanning.Scans(self.private, lambda: scans.command(self.settings.reader), self.file, self.index.document, self.update)
        self.tickets, self.ticket_note = None, None
        try:
            if tickets.TEMPLATE.is_dir():       # the public copy has none: no Report
                self.tickets = tickets.routes(ticket_store if ticket_store is not None else tickets.folder(), self.port)
        except Exception as error:      # the page works without tickets, and says why
            self.ticket_note = f'No tickets: their store does not open ({type(error).__name__}: {error})'

    def aim(self):
        """The index follows the folders chosen, and the one of the fetched PDFs when it is in none of them."""
        kept = self.settings
        self.index.library, self.index.left_out, self.index.others = kept.library, kept.left_out, kept.others + places.besides(kept.folders(), kept.downloads)

    def update(self):
        self.updates.start(self.index, self._trim)

    def _trim(self):
        try:
            self.settings.trim(self.index.spread)
        except Exception:                       # they stay as they were: the index is up to date all the same
            traceback.print_exc()

    def server_close(self):
        self.updates.stop.set()
        if hasattr(self, 'online'):
            self.online.stop()
        super().server_close()
        self.updates.halt(20)
        if hasattr(self, 'names'):
            self.names.close()
            self.listings.halt(20)
        if hasattr(self, 'scans'):
            self.scans.close(20)
            self.wanted.close(20)
        if hasattr(self, 'online'):
            self.online.stop(seconds=3)

    def file(self, ident, place=None):
        """The document of this identifier, or None: a file, still inside the library once its links are followed. `place`: this one of its places, as the index names it."""
        if not IDENTIFIER.fullmatch(ident):
            return None
        return self._followed(self.index.file(ident, place))

    def _followed(self, named):
        try:
            path = named.resolve(strict=True) if named else None
            return path if path and any(path.is_relative_to(f.resolve()) for f in self.index.folders()) and path.is_file() else None
        except (OSError, RuntimeError):
            return None

    # ---- the addresses: a dictionary in, a dictionary out

    def start(self, _):
        notes = [text for text in (self.settings.note, self.ticket_note) if text]
        return {'version': VERSION, 'overview': self.index.overview(), 'starred': self.settings.starred, 'private': str(self.private),
                'tickets': self.tickets is not None, 'trash': trash.HERE, 'notes': notes, 'services': self._told_services(), 'wanted': self.wanted.left(), **self.progress(None)}

    def progress(self, _):
        folders = self.index.folders()
        return {'progress': {**self.updates.now, 'ended': self.updates.done},
                'library': {'path': ' · '.join(map(str, self.settings.folders())), 'here': any(map(here, folders)), 'chosen': bool(self.settings.folders())}}

    def search(self, given):
        text = {key: given.get(key) or None for key in ('kind', 'folder', 'state')}
        if text['folder'] == '/':
            text['folder'] = ''         # the files that are in no folder
        years = 'none' if given.get('from') == 'none' else tuple(whole(given.get(key), 0, 9999) for key in ('from', 'to'))
        sort = given.get('sort') or 'relevance'
        if sort.removeprefix('-') not in SORTS:
            raise Refusal('No such order')
        found = self.index.search(given.get('q', '')[:QUERY], **text, years=years, ids=self.settings.starred if given.get('starred') else None,
                                  starred=self.settings.starred, sort=sort, limit=whole(given.get('limit'), 1, MOST) or 50,
                                  offset=whole(given.get('offset'), 0, 10 ** 9) or 0)
        return dataclasses.asdict(found)

    def document(self, given):
        found = self.index.document(given.get('id', ''), given.get('q', '')[:QUERY])
        if found is None:
            raise Refusal('This document is no longer in the index')
        return {'document': found}

    def scanned(self, given):
        """The scans asked for, and with `look` the program that would read one: null when there is none here."""
        return {'scans': self.scans.told(), **({'reader': self.scans.look()} if given.get('look') else {})}

    def scan(self, given):
        ident = str(given.get('id'))
        if not IDENTIFIER.fullmatch(ident):
            raise Refusal('This document is no longer in the index')
        self.scans.ask(ident)
        return self.scanned({})

    def stop_scan(self, given):
        self.scans.stop(str(given.get('id')))
        return self.scanned({})

    def bibtex(self, given):
        self.index.own.paths = [Path(p) for p in self.settings.references]
        found = self.index.reference(given.get('id', ''))
        if found is None:
            raise Refusal('This document is no longer in the index')
        doi = self.index.document(given['id'])['doi']
        return {'text': bibtex.write(found[0]), 'notes': found[1], 'crossref': bool(doi) and self.crossref.known(doi) is None}

    def complete(self, given):
        """The same, once Crossref has been asked for this document: its DOI goes there, nothing else."""
        found = self.index.document(str(given.get('id')))
        if found is None:
            raise Refusal('This document is no longer in the index')
        try:
            self.crossref.ask(found['doi'])
        except crossref.Unanswered as reason:
            raise Refusal(str(reason)) from None
        return self.bibtex({'id': found['id']})

    def references(self, given):
        """The user's .bib files: kept in the settings, or one of them in the one form, what is to be looked at in comments. The file itself is never written."""
        if 'files' in given:
            files = given['files']
            if not isinstance(files, list) or not all(isinstance(name, str) for name in files):
                raise Refusal('files: a list of paths')
            files = list(dict.fromkeys(str(Path(name.strip()).expanduser()) for name in files))
            for name in files:
                if name not in self.settings.references and not (name.endswith('.bib') and Path(name).is_absolute() and Path(name).is_file()):
                    raise Refusal('No such .bib file: its whole path is needed')
            self.settings.change(references=files)
        elif 'standard' in given:
            if given['standard'] not in self.settings.references:
                raise Refusal('This file is not in the list')
            try:
                text = Path(given['standard']).read_text('utf-8', 'replace')
            except OSError as error:
                raise Refusal(f'This file cannot be read ({error.strerror})') from None
            return dict(zip(('text', 'entries', 'to_see'), bibtex.whole(text)))
        return {'files': [{'path': name, 'here': Path(name).is_file()} for name in self.settings.references]}

    def light(self, given):
        """Where the words of a query stand in the text of a page, as the reader has it."""
        q, text = given.get('q'), given.get('text')
        if not isinstance(q, str) or not isinstance(text, str):
            raise Refusal('Words and a text are needed')
        return self.index.light(q[:QUERY], text)

    def _there(self, given):
        path = self.file(str(given.get('id')))
        if path is None:
            raise Refusal('This document is no longer in its place')
        return path

    def open(self, given):
        documents.show(self._there(given), whole(given.get('page'), 1, 10 ** 6) or 1)
        return {}

    def reveal(self, given):
        """The folder of a document, or of this one of its places: of the link itself, when it is one."""
        ident, place = str(given.get('id')), given.get('place')
        named = self.index.file(ident, place) if IDENTIFIER.fullmatch(ident) and isinstance(place, str | None) else None
        if self._followed(named) is None:
            raise Refusal('This document is no longer in its place')
        documents.reveal(named)
        return {}

    def star(self, given):
        ident, on = given.get('id'), given.get('on')
        if not isinstance(ident, str) or not IDENTIFIER.fullmatch(ident) or not isinstance(on, bool) or on and self.index.document(ident) is None:
            raise Refusal('This document is no longer in the index')
        self.settings.star(ident, on)
        return {'starred': self.settings.starred}

    def duplicates(self, given):
        """What is there more than once, for the words typed; those that the user leaves as they are, apart."""
        which = given.get('which') or None
        if which not in (None, *duplicates.KINDS):
            raise Refusal('No such kind')
        return self.index.duplicates(given.get('q', '')[:QUERY], which=which, kept=self.settings.kept)

    def keep(self, given):
        mark, on = given.get('mark'), given.get('keep')
        if not isinstance(mark, str) or len(mark) > duplicates.LONGEST or not duplicates.MARK.fullmatch(mark) or not isinstance(on, bool):
            raise Refusal('Which documents?')
        self.settings.keep(mark, on)
        return {}

    def discard(self, given):
        """A duplicate, this one of its places, to the trash of the computer: only while another file of its group is there. Both are looked at now: they are what
        the page showed, whatever has changed on the disk since."""
        ident, place = given.get('id'), given.get('place')
        if not isinstance(ident, str) or not IDENTIFIER.fullmatch(ident) or not isinstance(place, str):
            raise Refusal('Which file?')
        with self._bin:                 # one after the other: two at once could take both copies
            group = next((g['documents'] for g in self.index.duplicates()['groups'] if any(d['id'] == ident and place in d['places'] for d in g['documents'])), [])
            file = self.index.file(ident, place)
            why = ('This file is no longer there' if file is None else 'This file has changed: it stays' if not is_of(file, ident) else '' if any(
                is_of(self.index.file(d['id'], p), d['id']) for d in group for p in d['places'] if (d['id'], p) != (ident, place)) else 'No other copy is there now: it stays')
            if why:
                self.update()
                raise Refusal(why)
            moved, key = trash.put(file), secrets.token_hex(8)
            self.trashed[key] = moved
        self.update()
        return {'undo': key}

    def restore(self, given):
        """What went to the trash, where it was."""
        moved = self.trashed.get(str(given.get('undo')))
        if moved is None:
            raise Refusal('Look in the trash of the computer')
        trash.back(moved)
        del self.trashed[given['undo']]
        self.update()
        return {}

    def unnamed(self, given):
        """The files that have not the name of the library, the last arrived first, with the one proposed once it is read; for the words typed."""
        state = given.get('state') or None
        if state not in (None, 'sure', 'check'):
            raise Refusal('No such state')
        files, counts, left = [], {'sure': 0, 'check': 0}, 0
        for ident, place, kind, path in self.index.unnamed(given.get('q', '')[:QUERY]):
            try:
                row = self.names.told(path, place)
            except renaming.Unnamed:
                continue
            left += row is None
            if row:
                counts[row['state']] += 1
            if state is None or row and row['state'] == state:
                files.append({'id': ident, 'place': place, 'kind': kind, 'proposal': row})
        return {'files': files, 'counts': counts, 'left': left}

    def _named(self, given):
        """(the file that this document is at this place, its place): its first one when none is said."""
        ident, place = given.get('id'), given.get('place')
        if not isinstance(ident, str) or not IDENTIFIER.fullmatch(ident) or not isinstance(place, str | None):
            raise Refusal('Which file?')
        file = self.index.file(ident, place or None)
        if file is None:
            raise Refusal('This document is no longer in its place')
        return file

    def name(self, given):
        """What a document says for its name, whatever the one it has."""
        file = self._named(given)
        try:
            return {'file': file.name, 'proposal': self.names.now(file, given.get('place') or file.name)}
        except renaming.Unnamed as reason:
            raise Refusal(str(reason)) from None

    def _new(self, one):
        file = self._named(one)
        if not all(isinstance(one.get(k, ''), str | int | None) and len(str(one.get(k))) <= QUERY for k in ('year', 'author', 'venue', 'title')):
            raise Refusal('Which name?')
        try:
            return file, renaming.new_name(file, one)
        except renaming.Unnamed as reason:
            raise Refusal(str(reason)) from None

    def rename(self, given):
        """Each file under the name that its fields make, in its folder; `look`: that name alone, or why not. Each is looked at now: it is the document that the page
        showed. What is refused stays as it is, the others are done."""
        files = given.get('files')
        if not isinstance(files, list) or not files or not all(isinstance(one, dict) for one in files):
            raise Refusal('files: a list of documents')
        if given.get('look'):
            return {'name': self._new(files[0])[1].name}
        done, refused = [], []
        with self._bin:                 # not while a copy goes to the trash
            for one in files:
                try:
                    was, now = self._new(one)
                    if not is_of(was, one['id']):
                        raise Refusal('This file has changed: look for new documents first')
                    renaming.move(was, now, self.private)
                    done.append((was, now))
                except (Refusal, renaming.Unnamed) as reason:
                    refused.append({'place': str(one.get('place') or ''), 'why': str(reason)})
            key = secrets.token_hex(8)
            if done:
                self.renamed[key] = done
        self.update()
        if not done:
            raise Refusal(refused[0]['why'])
        return {'undo': key, 'done': len(done), 'name': done[-1][1].name, 'refused': refused}

    def unname(self, given):
        """The former names, all those of this press."""
        done = self.renamed.get(str(given.get('undo')))
        if not done:
            raise Refusal('Their former names are in renamed.jsonl')
        with self._bin:
            for one in reversed(list(done)):
                try:
                    renaming.back(*one, self.private)
                    done.remove(one)
                except renaming.Unnamed as reason:
                    why = str(reason)
        self.update()
        if done:
            raise Refusal(f'{len(done)} not renamed: {why}' if len(done) > 1 else why)
        del self.renamed[given['undo']]
        return {}

    def start_update(self, _):
        if not self.updates.running():
            self.aim()                  # the disk of the fetched PDFs may be back
            self.update()
        return self.progress(None)

    def stop_update(self, _):
        self.updates.halt()
        return self.progress(None)

    def choices(self, given):
        """The folders of the library, those left out, the folder of the fetched PDFs, the services asked; with a value, changed, and the index brought up to date
        when it is concerned; `look`: only what would leave it."""
        kept = self.settings
        if given:
            new = {}
            if 'folders' in given:
                folders = self._folders(given['folders'])
                if given.get('look'):
                    return {'leaves': self.index.leaving(folders + places.besides(folders, kept.downloads))}
                new.update(library=folders[0] if folders else None, others=folders[1:])
                if new['library'] != kept.library:
                    new['left_out'] = []                # they were folders of the first one
            if 'left_out' in given:
                new['left_out'] = sorted(set(texts(given, 'left_out')))
            if 'not_asked' in given:
                new['not_asked'] = [name for name in SOURCES if name in texts(given, 'not_asked')]
            if 'downloads' in given:
                new['downloads'] = coming = self._folder(given['downloads'])
                for folder in folders if 'folders' in given else kept.folders():
                    if folder != coming and places.within(folder, coming):
                        raise Refusal(f'{folder.name or folder} is inside {coming.name or coming}: its documents would be there twice')
            if not new:
                raise Refusal('Nothing to change')
            kept.change(**new)
            if new.keys() - {'not_asked'}:
                self.aim()
                self.updates.halt()
                self.update()
        counts = {k['value']: k['count'] for k in self.index.overview()['folders'] if k['value']}
        try:
            there = {unicodedata.normalize('NFC', p.name): 'a link: add its folder' if p.is_symlink() else 'its name is one of those left aside' if NOT_READ.match(p.name) else None
                     for p in kept.library.iterdir() if p.is_dir() and not p.name.startswith('.')} if kept.library else {}
        except OSError:
            there = {}
        names = sorted({*there, *(n for n in counts if '/' not in n and '\\' not in n), *kept.left_out}, key=str.casefold)
        coming = self.downloads()
        return {**self.progress(None), 'folders': [{'path': str(f), 'here': here(f)} for f in kept.folders()], 'left_out': kept.left_out, 'tops': [{'value': n, 'count': counts.get(n, 0), 'shut': there.get(n)} for n in names],
                'downloads': {'path': str(coming), 'here': coming.is_dir()}, 'services': self._told_services()}

    def _folder(self, name):
        """A folder that a person typed or chose, there and readable; not this program's own."""
        if not isinstance(name, str) or not name.strip():
            raise Refusal('Which folder?')
        try:
            folder = Path(name.strip()).expanduser()
            if not folder.is_absolute():
                raise Refusal('The whole path of the folder is needed')
            folder = Path(os.path.normpath(folder))
            there = folder.is_dir()
        except (OSError, RuntimeError, ValueError):         # a name too long, ~nobody, signs that no path holds
            there = False
        if not there:
            raise Refusal('No such folder')
        if places.within(folder, self.private):
            raise Refusal('This folder is that of the application')
        if not os.access(folder, os.R_OK | os.X_OK):
            raise Refusal('This folder cannot be read')
        return folder

    def _folders(self, given):
        """The folders wanted: those of now stay as they are, one more is looked at, and is in none of the others."""
        if not isinstance(given, list) or not all(isinstance(name, str) for name in given) or len(given) > MOST_FOLDERS:
            raise Refusal('folders: a list of paths')
        known, folders = {str(f): f for f in self.settings.folders()}, []
        for name in given:
            folder = known.get(name) or self._folder(name)
            for other in folders:
                if folder == other or places.within(folder, other) or places.within(other, folder):
                    raise Refusal(f'{folder.name or folder} and {other.name or other}: one is inside the other' if folder != other else 'This folder is in the list')
            coming = self.downloads()
            if name not in known and folder != coming and places.within(folder, coming):
                raise Refusal(f'{folder.name} is inside {coming.name or coming}, that of the downloads, which is read already')
            folders.append(folder)
        return folders

    def look(self, given):
        """What a folder of this computer holds, to choose one."""
        try:
            return places.look(given.get('path', ''))
        except places.Closed as reason:
            raise Refusal(str(reason)) from None

    # ---- the list of the whole library

    def listed(self, _):
        return self.listings.told()

    def list_all(self, given):
        """The list of the whole library, or of `folder`, written in the Downloads; with `disk`, what this one holds that it has not."""
        folder = self._folder(given['folder']) if given.get('folder') else None
        if 'disk' in given:
            self.listings.begin('compare', folder, self._folder(given['disk']))
        else:
            self.listings.begin('export', folder)
        return self.listed(None)

    def stop_listing(self, _):
        self.listings.halt()
        return {}

    def save_comparison(self, _):
        return {'written': self.listings.save()}

    def reveal_list(self, _):
        if not self.listings.written or not self.listings.written[0].is_file():
            raise Refusal('This file is no longer in its place')
        documents.reveal(self.listings.written[0])
        return {}

    # ---- the papers that are not here

    def downloads(self):
        return self.settings.downloads or places.downloads()

    def _told_services(self):
        return [{'id': name, 'name': s.name, 'on': name not in self.settings.not_asked} for name, s in SOURCES.items()]

    def _services(self):
        return [name for name in SOURCES if name not in self.settings.not_asked]

    def ask_online(self, given):
        """The words typed go to the services chosen, and nothing else; `known`: only what they answered before."""
        q = given.get('q')
        if not isinstance(q, str):
            raise Refusal('Which words?')
        if not given.get('known'):
            self.online.ask(q[:QUERY], self._services(), more=given.get('more') is True)
        return self.told_online({'q': q})

    def told_online(self, given):
        """What came so far; with `seen`, as soon as there is more."""
        seen = whole(given.get('seen'), 0, 10 ** 6)
        told = self.online.told(given.get('q', '')[:QUERY], self._services(), seen or 0, 0 if seen is None else LONGEST_WAIT)
        for p in told['papers'] if told else ():
            there = self.wanted.list.find(doi=p['doi'], title=p['title'], year=p['year'], link='' if p['doi'] else p['page'])
            p['wanted'] = there and there['id']
        return {'asked': False} if told is None else {'asked': True, **told}

    def fetch(self, given):
        """The free PDF of a paper of the list into the folder of the downloads, which is read with the others."""
        def done(path, sha):
            self.aim()
            self.update()
        folder = self.downloads()
        if self.settings.downloads and not folder.is_dir():
            raise Refusal(f'{folder} is not there')
        self.online.fetch(given.get('id'), folder, done)
        return {'fetches': self.online.coming()}

    def fetched(self, _):
        return {'fetches': self.online.coming(), **self.progress(None)}

    def stop_fetch(self, given):
        self.online.stop(str(given.get('id')))
        return {}

    def online_bibtex(self, given):
        """The reference of a paper of the list; its DOI, if it has one, goes to Crossref."""
        paper = self.online.paper(given.get('id'))
        known = self.crossref.known(paper['doi'])
        if paper['doi'] and not known and not of_arxiv(paper['doi']):
            try:
                self.crossref.ask(paper['doi'])
                known = self.crossref.known(paper['doi'])
            except crossref.Unanswered:
                pass
        entry, notes = self.online.reference(paper, known)
        return {'text': bibtex.write(entry), 'notes': notes}

    def open_online(self, given):
        """In the computer's own browser, where the user's accounts are: the page of a paper of the list, or the same words at a site that no program may ask."""
        site = ELSEWHERE.get(given.get('site'))
        if site and isinstance(given.get('q'), str):
            url = site + urllib.parse.quote(given['q'][:QUERY], safe='')
        else:
            url = self.online.page(self.online.paper(given.get('id')))
        if not url:
            raise Refusal('No page is known for this paper')
        try:
            documents.browse(checked(url))
        except Failed as reason:
            raise Refusal(f'This page has no good address: {reason}') from None
        return {}

    # ---- the papers to download later

    def _brought(self):
        self.aim()
        self.update()

    def wanted_papers(self, _):
        return self.wanted.told()

    def want(self, given):
        """DOIs, links, a .tsv or a .bib as a text; or `id`, a paper of the list online, with why its PDF did not come."""
        if 'id' in given:
            p = self.online.paper(given['id'])
            fetch = self.online.coming().get(p['id']) or {}
            why, said = wants.why_failed(fetch.get('why')) if fetch.get('state') == 'failed' and fetch['why'] != 'stopped' else ('' if p['pdfs'] else 'closed', '')
            rows = [{'doi': p['doi'], 'link': '' if p['doi'] else p['page'], 'title': p['title'], 'authors': '; '.join(p['authors']), 'year': p['year'], 'venue': p['venue'], 'kind': p['kind'], 'why': why, 'said': said}]
        else:
            if not isinstance(given.get('text'), str) or not isinstance(given.get('project', ''), str):
                raise Refusal('Which papers?')
            rows = wants.read(given['text'])
            if not rows:
                raise Refusal('No DOI and no link there')
        told = self.wanted.list.add(rows, project=given.get('project', ''))
        return {**told, **self.wanted.told()}

    def change_wanted(self, given):
        ident, new = given.get('id'), {k: given[k] for k in ('first', 'got') if isinstance(given.get(k), bool)}
        if not new:
            raise Refusal('Nothing to change')
        self.wanted.list.change(ident, **new)
        return self.wanted.told()

    def drop_wanted(self, given):
        ids = given.get('ids')
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise Refusal('ids: a list of papers')
        gone, key = self.wanted.list.drop(ids), secrets.token_hex(8)
        self.dropped[key] = gone
        return {'undo': key, 'gone': len(gone), **self.wanted.told()}

    def restore_wanted(self, given):
        gone = self.dropped.pop(str(given.get('undo')), None)
        if gone is None:
            raise Refusal('These papers cannot be put back')
        self.wanted.list.back(gone)
        return self.wanted.told()

    def complete_wanted(self, given):
        """The title, the authors and the year of a paper known by its DOI alone: it goes to Crossref, nothing else."""
        p = next((p for p in self.wanted.list.papers() if p['id'] == given.get('id')), None)
        if p is None:
            raise Refusal('This paper is no longer in the list')
        known = self.crossref.known(p['doi'])
        if not known:
            try:
                self.crossref.ask(p['doi'])
            except crossref.Unanswered as reason:
                raise Refusal(str(reason)) from None
            known = self.crossref.known(p['doi'])
        said = wants.read(bibtex.write((known[0], p['key'] or 'x', known[1])))
        self.wanted.list.change(p['id'], **{k: said[0][k] for k in ('title', 'authors', 'year', 'venue', 'kind') if said and said[0][k] and not (k != 'kind' and p[k])})
        return self.wanted.told()

    def open_wanted(self, given):
        """One paper in the computer's own browser, where the user's accounts are; `site`: its title at one of the sites that no program may ask."""
        p = next((p for p in self.wanted.list.papers() if p['id'] == given.get('id')), None)
        if p is None:
            raise Refusal('This paper is no longer in the list')
        site = ELSEWHERE.get(given.get('site'))
        url = site + urllib.parse.quote((p['title'] or p['doi'])[:QUERY], safe='') if site else wants.address(p)
        if not url:
            raise Refusal('No page is known for this paper')
        try:
            documents.browse(checked(url))
        except Failed as reason:
            raise Refusal(f'This page has no good address: {reason}') from None
        self.wanted.list.change(p['id'], opened=datetime.date.today().isoformat())
        return self.wanted.told()

    def look_wanted(self, _):
        """What the user's browser has brought since."""
        self.wanted.look()
        return self.wanted.told()

    def wanted_file(self, given):
        """The list as a file, for the page to give: `form`: tsv or bib."""
        write = {'tsv': wants.write_table, 'bib': wants.write_bib}.get(given.get('form'))
        if write is None:
            raise Refusal('form: tsv or bib')
        return {'text': write(self.wanted.papers())}

    def version(self, _):
        return {'app': APP, 'version': VERSION}


def texts(given, name):
    if not isinstance(given[name], list) or not all(isinstance(one, str) for one in given[name]):
        raise Refusal(f'{name}: a list of names')
    return given[name]


def whole(value, least, most):
    """A whole number, or None when nothing is given."""
    if value in (None, ''):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        number = least - 1
    if isinstance(value, float) or not least <= number <= most:
        raise Refusal(f'A whole number from {least} to {most} is needed')
    return number


READ = {'/api/start': Server.start, '/api/progress': Server.progress, '/api/search': Server.search, '/api/document': Server.document,
        '/api/bibtex': Server.bibtex, '/api/settings': Server.choices, '/api/references': Server.references, '/api/version': Server.version,
        '/api/folders': Server.look, '/api/duplicates': Server.duplicates, '/api/names': Server.unnamed, '/api/name': Server.name, '/api/online': Server.told_online, '/api/fetched': Server.fetched, '/api/listing': Server.listed,
        '/api/scans': Server.scanned, '/api/wanted': Server.wanted_papers, '/api/wanted/file': Server.wanted_file}
WRITE = {'/api/light': Server.light, '/api/open': Server.open, '/api/reveal': Server.reveal, '/api/star': Server.star, '/api/duplicates': Server.keep, '/api/trash': Server.discard,
         '/api/restore': Server.restore, '/api/rename': Server.rename, '/api/unname': Server.unname, '/api/update': Server.start_update,
         '/api/stop': Server.stop_update, '/api/settings': Server.choices, '/api/references': Server.references, '/api/crossref': Server.complete, '/api/alive': Server.progress,
         '/api/listing': Server.list_all, '/api/listing/stop': Server.stop_listing, '/api/listing/save': Server.save_comparison, '/api/listing/reveal': Server.reveal_list,
         '/api/online': Server.ask_online, '/api/fetch': Server.fetch, '/api/fetch/stop': Server.stop_fetch, '/api/online/bibtex': Server.online_bibtex, '/api/online/open': Server.open_online,
         '/api/scan': Server.scan, '/api/scan/stop': Server.stop_scan,
         '/api/wanted': Server.want, '/api/wanted/change': Server.change_wanted, '/api/wanted/drop': Server.drop_wanted, '/api/wanted/back': Server.restore_wanted,
         '/api/wanted/complete': Server.complete_wanted, '/api/wanted/open': Server.open_wanted, '/api/wanted/look': Server.look_wanted}


def part(asked, size):
    """What `Range` asks of a file of this size: (first, last), None for the whole file, False when there is nothing there."""
    found = re.fullmatch(r'\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*', asked or '', re.A)
    if not found or found[1] == found[2] == '' or len(asked) > 60:
        return None                     # none, several, or not understood: the whole file is a right answer
    first, last = (int(n) if n else None for n in found.groups())
    if first is None:
        first, last = max(0, size - last), size - 1 if last else -1
    elif last is not None and last < first:
        return None
    last = size - 1 if last is None else min(last, size - 1)
    return (first, last) if first <= last else False


class Request(http.server.BaseHTTPRequestHandler):
    server_version, sys_version = 'LiteratureSearch', ''
    timeout = 60

    def log_message(self, *args):
        pass

    def _head(self, code, kind, size, headers):
        self.send_response(code)
        for name, value in {'Content-Type': kind, 'Content-Length': size, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                            'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin', **headers}.items():
            self.send_header(name, str(value))
        self.end_headers()

    def _send(self, code, body, kind='text/plain; charset=utf-8', **headers):
        body = body.encode('utf-8') if isinstance(body, str) else body
        try:
            self._head(code, kind, len(body), headers)
            if self.command != 'HEAD':
                self.wfile.write(body)
        except ConnectionError:
            pass                        # the page went away

    def _answer(self, action, given):
        """What cannot be done is refused in a sentence; anything else that fails is a fault of the program, and says so."""
        self.server.seen = time.monotonic()
        try:
            reply = {'ok': True, **action(self.server, given)}
        except (Refusal, Refused, SettingsError, listings.Refused, scanning.Refused, trash.NoTrash, wants.Unwanted) as refusal:
            reply = {'ok': False, 'message': str(refusal)}
        except Damaged:
            self.server.start_update(None)
            reply = {'ok': False, 'message': 'The index was damaged: it is being made again'}
        except Exception as error:
            traceback.print_exc()
            reply = {'ok': False, 'message': unexpected(error)}
        self._send(200, json.dumps(reply, allow_nan=False), 'application/json')     # ASCII: a file's name may hold bytes that are no text

    def _here(self):
        names = (f'{HOST}:{self.server.port}', f'localhost:{self.server.port}')
        if self.headers.get('Host', '') not in names:
            self._send(403, 'Host refused')
        elif self.headers.get('Origin') not in (None, *(f'http://{name}' for name in names)):
            self._send(403, 'Origin refused')
        elif self.headers.get('Sec-Fetch-Site', 'none') not in ('none', 'same-origin') and self.path != '/':
            self._send(403, 'Another site is refused')
        else:
            return True
        return False

    def _ticket(self, path):
        if path != tickets.ROUTE and not path.startswith(tickets.ROUTE + '/'):
            return False
        if self.server.tickets is None:
            self._send(404, json.dumps({'error': self.server.ticket_note}), 'application/json')
        elif self.command == 'HEAD':
            self._send(405, 'GET and POST only')
        else:
            self.server.tickets.serve(self)     # it checks Host, Origin and the session's token itself
        return True

    def _document(self, given):
        """The PDF itself, whole or the part asked for."""
        path = self.server.file(given.get('id', ''))
        try:
            file = open(path, 'rb') if path else None
        except OSError:
            file = None
        if file is None:
            return self._send(404, 'This document is no longer in its place')
        with file:
            facts = os.fstat(file.fileno())
            if not stat.S_ISREG(facts.st_mode):
                return self._send(404, 'Not a file')
            size, mark = facts.st_size, f'"{facts.st_mtime_ns:x}-{facts.st_size:x}"'
            asked = part(self.headers.get('Range'), size) if self.headers.get('If-Range', mark) == mark else None
            headers = {'Accept-Ranges': 'bytes', 'ETag': mark, 'Content-Security-Policy': DOCUMENT_POLICY,
                       'Content-Disposition': f"inline; filename*=UTF-8''{urllib.parse.quote(os.fsencode(path.name), safe='')}"}
            if asked is False:
                return self._send(416, 'Nothing there', **{'Content-Range': f'bytes */{size}'})
            first, last = asked or (0, size - 1)
            if asked:
                headers['Content-Range'] = f'bytes {first}-{last}/{size}'
            try:
                self._head(206 if asked else 200, 'application/pdf', last - first + 1, headers)
                left = last - first + 1 if self.command != 'HEAD' else 0
                file.seek(first)
                while left > 0 and (piece := file.read(min(PIECE, left))):
                    self.wfile.write(piece)
                    left -= len(piece)
            except (ConnectionError, TimeoutError):
                pass                    # the viewer has what it wanted, or was closed
            if left > 0:
                self.close_connection = True

    def _picture(self, given):
        try:
            page = whole(given.get('page'), 1, 10 ** 6) or 1
        except Refusal as refusal:
            return self._send(400, str(refusal))
        ident = given.get('id', '')
        path = self.server.file(ident)
        made = documents.picture(path, ident, page, self.server.private / 'thumbs') if path else None
        if made is None:
            return self._send(404, 'No picture of this page')
        body = made.read_bytes()        # the document may have changed under its identifier: the browser asks each time
        headers = {'Cache-Control': 'private, no-cache', 'ETag': f'"{zlib.crc32(body):08x}-{len(body):x}"'}
        same = self.headers.get('If-None-Match') == headers['ETag']
        self._send(304 if same else 200, b'' if same else body, 'image/jpeg', **headers)

    def _url(self):
        """What is asked, or None for what is no address (« http://[ »)."""
        try:
            return urllib.parse.urlsplit(self.path)
        except ValueError:
            self._send(400, 'Not understood')

    def do_GET(self):
        url = self._url()
        if url is None or self._ticket(url.path) or not self._here():
            return
        path = url.path
        given = dict(urllib.parse.parse_qsl(url.query, errors='replace'))
        if path in ('/', '/index.html'):
            tags = tickets.tags(self.server.tickets.token) if self.server.tickets else ''
            page = (WEB / 'index.html').read_text(encoding='utf-8').replace('<!--tickets-->', tags, 1)
            self._send(200, page, TYPES['.html'], **{'Content-Security-Policy': POLICY})
        elif path == '/file':
            self._document(given)
        elif path == '/thumb':
            self._picture(given)
        elif path in READ:
            self._answer(READ[path], given if path != '/api/settings' else None)
        else:
            file = RECEIVED.get(path)
            if file is None and path.startswith('/web/') and '/' not in path[5:] and '\\' not in path:
                file = WEB / path[5:]
            if file is None or file.suffix not in TYPES or file.suffix == '.html' or not file.is_file():
                self._send(404, 'Not found')
            else:
                self._send(200, file.read_bytes(), TYPES[file.suffix], **{'Content-Security-Policy': POLICY})

    do_HEAD = do_GET

    def do_POST(self):
        url = self._url()
        if url is None or self._ticket(url.path) or not self._here():
            return
        path = url.path
        if path not in WRITE:
            return self._send(404, 'Not found')
        if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
            return self._send(415, 'JSON is needed')
        size = self.headers.get('Content-Length', '')
        if not size.isascii() or not size.isdigit():
            return self._send(411, 'Content-Length is needed')
        if int(size) > BODY:
            return self._send(413, 'Too large')
        try:
            body = json.loads(self.rfile.read(int(size)).decode('utf-8'))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, RecursionError, OSError):
            return self._send(400, 'Not understood: a JSON object is needed')
        self._answer(WRITE[path], body)

    def _refuse(self):
        self._send(405, 'GET and POST only')

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _refuse


# ---- the window ------------------------------------------------------------------------------------------------------------------

def already(port):
    """Is this port answered by this application?"""
    connection = http.client.HTTPConnection(HOST, port, timeout=2)
    try:
        connection.request('GET', '/api/version')
        reply = connection.getresponse()
        return reply.status == 200 and json.loads(reply.read(4096)).get('app') == APP
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def wait(server, shown):
    """Until the window closes. A browser that hands the page to a window already open ends at once: then, until the page is silent."""
    begun = time.monotonic()
    while shown is not None and shown.poll() is None:
        time.sleep(0.3)
    if shown is not None and time.monotonic() - begun > 5:
        return
    while time.monotonic() - server.seen < SILENCE:
        time.sleep(1)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--no-window', action='store_true', help='Ctrl+C stops it')
    options = parser.parse_args(arguments)
    url = f'http://{HOST}:{options.port}/'
    print(f'{APP} {VERSION}')
    if already(options.port):
        print(f'Already running: {url}')
        if not options.no_window:
            window.show(url)
        return 0
    try:
        server = Server(options.port)
    except (OSError, OverflowError) as error:
        print(f'Port {options.port} cannot be used ({error}). Close the program that holds it, then start again.', file=sys.stderr)
        return 1
    threading.Thread(target=server.serve_forever, name='server', daemon=True).start()
    server.update()
    print(f'Ready: {url}' + (f'\n{server.ticket_note}' if server.ticket_note else ''), flush=True)
    try:
        if options.no_window:
            while True:
                time.sleep(3600)
        wait(server, window.show(url))
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
