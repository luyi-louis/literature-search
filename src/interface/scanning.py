"""The scans asked for in the page, read one after the other by the program that the user named (library/scans.py), in a thread: a document is sent at his press only, and to that program only."""
import hashlib
import threading
import time

from library import pdf, scans

LOOKED = 60.0                           # s that what the program says of itself is believed


class Refused(Exception):
    """What cannot be read, in one sentence for the page."""


class Scans:
    """`file`(id): the PDF, or None; `known`(id): what the index has of it; `filed`(): the index is to take in what was read."""

    def __init__(self, private, words, file, known, filed):
        self.private, self.words, self.file, self.known, self.filed = private, words, file, known, filed
        self.asked, self.lock, self.wake = {}, threading.Lock(), threading.Condition()
        self.process, self.reading, self.over, self.thread = None, None, False, None
        self.reader, self.looked = None, -LOOKED

    def look(self):
        """The program, as it is now: None when there is none, or when it is not here."""
        with self.lock:
            if self.words() and time.monotonic() - self.looked > LOOKED:
                self.reader, self.looked = scans.look(self.words()), time.monotonic()
            return self.reader if self.words() else None

    def ask(self, ident):
        known = self.known(ident)
        if known is None or self.file(ident) is None:
            raise Refused('This document is no longer in its place')
        if known['state'] != 'no_text':
            raise Refused('This document has its text')
        if not self.words():
            raise Refused('No program is there to read it')
        with self.wake:
            if self.asked.get(ident, {}).get('state') not in ('queued', 'waits', 'works', 'filed'):
                self.asked[ident] = {'state': 'queued', 'why': None, 'since': time.monotonic(), 'pages': known['pages']}
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, name='scans', daemon=True)
                self.thread.start()
            self.wake.notify()

    def stop(self, ident):
        with self.wake:
            now = self.asked.get(ident)
            if now and now['state'] in ('queued', 'waits', 'works'):
                del self.asked[ident]
                if self.reading == ident and self.process:
                    self.process.terminate()

    def told(self):
        """{id: {state, why, seconds}}; states: queued, waits (for the program to be free), works, filed (the index takes it in), done, failed. A scan that is done is told once."""
        out = {}
        with self.wake:
            for ident, now in list(self.asked.items()):
                if now['state'] == 'filed' and (known := self.known(ident)) and known['state'] != 'no_text':
                    now['state'] = 'done'
                    del self.asked[ident]
                out[ident] = {'state': now['state'], 'why': now['why'], 'seconds': round(time.monotonic() - now['since'])}
        return out

    def close(self, seconds):
        with self.wake:
            self.over = True
            self.asked.clear()
            if self.process:
                self.process.terminate()
            self.wake.notify()
        if self.thread:
            self.thread.join(seconds)

    def _run(self):
        while True:
            with self.wake:
                while not self.over and not any(a['state'] == 'queued' for a in self.asked.values()):
                    self.wake.wait()
                if self.over:
                    return
                ident = next(i for i, a in self.asked.items() if a['state'] == 'queued')
                now, self.reading, self.process = self.asked[ident], ident, None
            try:
                self._read(ident, now)
            except scans.Unread as why:
                now.update(state='failed', why=str(why))
            except Exception as error:                  # one odd file does not stop the others
                now.update(state='failed', why=type(error).__name__)

    def _read(self, ident, now):
        def told(state):
            now.update(state=state, since=time.monotonic())

        def started(process):
            with self.wake:
                self.process = process
                if self.over or self.asked.get(ident) is not now:           # stopped meanwhile
                    process.terminate()
        text = read(self.private, self.words(), self.file(ident), ident, now['pages'], told, started)
        if text and self.asked.get(ident) is now:
            now.update(state='filed', since=time.monotonic())
            self.filed()


def read(private, words, path, ident, pages, told=lambda state: None, started=lambda process: None):
    """The scan read, and its text kept for the index; Unread when it cannot be."""
    if path is None:
        raise scans.Unread('no longer in its place')
    sha = _sha(path)
    if not sha.startswith(ident):
        raise scans.Unread('the file has changed since the index was made')
    text = scans.read(words, path, told, started)
    if pdf.scanned(pdf.Reading('no_text', None, pages), text) is None:
        raise scans.Unread('hardly a word on its pages')
    scans.keep(private, sha, text)
    return text


def _sha(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()
