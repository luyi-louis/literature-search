"""The list of the papers to download, for the page and for the terminal: which are here now, and those that the user's browser has just brought.

A paper of the list is here when the library holds it (its DOI, else its title), or when the user says so. His browser puts its PDFs in the Downloads, that the library does not read: `look` opens there the PDFs that
came since the list has papers, compares them with it, and copies the one that is wanted into the folder of the fetched PDFs, under its name. The file of the browser stays where it is; of the others nothing is kept.
"""
from datetime import datetime, timedelta
import os
from pathlib import Path
import secrets
import shutil
import threading
import traceback

from library import bibtex, pdf
from library.wanted import Unwanted, Wanted
from online import gather

LARGEST = 1 << 29                       # bytes, of a PDF that is opened: that of a download (online/net.py)
SETTLED = 1.0                           # s since a file was last written: a browser may still be at it
HEAD = 2000                             # characters of the first page, where a title is looked for
TITLE = 25                              # letters and digits: a shorter title is in too many pages


class Wanting:
    def __init__(self, private, held, incoming, coming, done=lambda: None):
        """held(doi, title, year): the document of the library that is this paper, or None; incoming(): the folder of the browser; coming(): that of the fetched PDFs; done(): called once PDFs came there."""
        self.list, self.held, self.incoming, self.coming, self.done = Wanted(private), held, incoming, coming, done
        self._read, self._lock, self._thread, self._stop = {}, threading.Lock(), None, threading.Event()
        self.taken = []                 # [(identifier, name of the file)] brought since the program began

    def papers(self):
        """Every paper, `here`: the identifier of its document, or None."""
        return [{**p, 'here': self.held(p['doi'] or None, p['title'], p['year'])} for p in self.list.papers()]

    def told(self):
        papers = self.papers()
        return {'papers': papers, 'left': sum(not (p['here'] or p['got']) for p in papers), 'looking': self.looking(), 'taken': [{'id': i, 'name': n} for i, n in self.taken], 'incoming': str(self.incoming()), 'coming': str(self.coming())}

    def left(self):
        """How many are still to be fetched; 0 when the list cannot be read."""
        try:
            return sum(not (p['here'] or p['got']) for p in self.papers())
        except Unwanted:
            return 0

    # ------------------------------------------------------------ what the browser brought

    def looking(self):
        return self._thread is not None and self._thread.is_alive()

    def look(self):
        with self._lock:
            if not self.looking():
                self._stop.clear()
                self._thread = threading.Thread(target=self._look, name='wanted', daemon=True)
                self._thread.start()

    def close(self, seconds=0):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(seconds)

    def _look(self):
        try:
            if self.take():
                self.done()
        except (Unwanted, OSError, pdf.Stopped, pdf.Failed):
            pass                        # looked at again the next time
        except Exception:
            traceback.print_exc()

    def _files(self, since):
        """The PDFs that came in the folder of the browser since that day, the last ones first; those beside it are not opened."""
        found = []
        try:
            with os.scandir(self.incoming()) as entries:
                for entry in entries:
                    if entry.name.startswith('.') or not entry.name.lower().endswith('.pdf') or not entry.is_file(follow_symlinks=False):
                        continue
                    state = entry.stat(follow_symlinks=False)
                    when = max(state.st_mtime, state.st_ctime)
                    if since <= when <= datetime.now().timestamp() - SETTLED and 0 < state.st_size <= LARGEST:
                        found.append((when, Path(entry.path), (entry.path, state.st_size, state.st_mtime_ns)))
        except OSError:
            pass                        # no such folder
        return sorted(found, key=lambda f: -f[0])

    def take(self):
        """The papers of the list that came there, copied where the library reads them: [(identifier, name)]."""
        folder, brought = Path(self.coming()), {i for i, name in self.taken if (Path(self.coming()) / name).is_file()}         # these wait for the index
        wanted = [p for p in self.papers() if not p['here'] and not p['got'] and p['id'] not in brought]
        if not wanted or folder == Path(self.incoming()):
            return []
        since, new = datetime.fromisoformat(min(p['since'] for p in wanted)) - timedelta(seconds=1), []
        for _, path, mark in self._files(since.timestamp()):
            if self._stop.is_set():
                break
            if mark not in self._read:
                reading = pdf.read(str(path), self._stop.is_set)
                self._read[mark] = (reading.doi or '').lower(), bibtex.flat((reading.pages or [''])[0][:HEAD]), bibtex.flat(reading.own_title or '')
            paper = _of(wanted, *self._read[mark])
            if paper and paper['id'] not in [i for i, _ in new]:
                new.append((paper['id'], self._copied(path, paper)))
        self.taken += new
        return new

    def _copied(self, path, paper):
        folder = Path(self.coming())
        folder.mkdir(parents=True, exist_ok=True)
        beside = folder / f'.{secrets.token_hex(6)}.part'
        try:
            shutil.copyfile(path, beside)
            return gather.put(beside, folder, gather.file_name({**paper, 'title': paper['title'] or path.stem, 'authors': [a.strip() for a in paper['authors'].split(';') if a.strip()]})).name
        finally:
            beside.unlink(missing_ok=True)


def _of(wanted, doi, page, title):
    """The paper of the list that a PDF is: by its DOI; without one, by its title, whole, at the head of its first page or in its own data."""
    if doi:
        return next((p for p in wanted if p['doi'] == doi), None)
    return next((p for p in wanted if len(t := bibtex.flat(p['title'])) >= TITLE and (t in page or t == title)), None)
