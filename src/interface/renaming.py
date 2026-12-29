"""A document given the name of the library (library/naming.py), in its own folder, at the press of the user only. Its content is not touched and nothing is written over;
each change is a line of private/renamed.jsonl, former name and new one, and is undone by the same way.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
from pathlib import Path
import threading

from library import naming


class Unnamed(Exception):
    """Why it keeps its name, in a sentence for the user."""


def new_name(path, fields):
    """The place it would have; Unnamed when it cannot."""
    if not str(fields.get('title') or '').strip():
        raise Unnamed('A title is needed')
    year = str(fields.get('year') or '').strip()
    if year and year != naming.NOBODY['year'] and not (len(year) == 4 and year.isascii() and year.isdigit()):
        raise Unnamed('A year has four figures')
    new = path.with_name(naming.file_name({**fields, 'year': year}, path.suffix.lower()))
    if not naming.follows(new.name):
        raise Unnamed('A title is needed')
    if new.name == path.name:
        raise Unnamed('This is its name already')
    if os.path.lexists(new) and not (new.name.casefold() == path.name.casefold() and os.path.samefile(new, path)):
        raise Unnamed('Another file of this folder has this name')
    return new


def move(was, now, log):
    """`log`: the folder of renamed.jsonl. Written there first: a file is never under a name that nothing tells."""
    try:
        with open(Path(log) / 'renamed.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'when': f'{datetime.now():%Y-%m-%dT%H:%M:%S}', 'was': os.fsencode(was).decode('utf-8', 'replace'), 'now': str(now)}, ensure_ascii=False) + '\n')
        os.rename(was, now)
    except OSError as error:
        raise Unnamed(f'It keeps its name ({error.strerror})') from None


def back(was, now, log):
    if not os.path.lexists(now):
        raise Unnamed('It is no longer in its place')
    if os.path.lexists(was) and not os.path.samefile(was, now):
        raise Unnamed('Another file has its former name now')
    move(now, was, log)


class Readings:
    """What each PDF says for its name, read once, two at a time, behind the page."""

    def __init__(self):
        self._known, self._lock, self._pool = {}, threading.Lock(), ThreadPoolExecutor(2, 'names')

    def _asked(self, path, place):
        try:
            s = os.stat(path)
        except OSError:
            raise Unnamed('This document is no longer in its place') from None
        key = str(path), s.st_size, s.st_mtime_ns
        with self._lock:
            if key not in self._known:
                self._known[key] = self._pool.submit(naming.propose, path, place)
            return self._known[key]

    def told(self, path, place):
        """The proposal, None while it is waited for."""
        asked = self._asked(path, place)
        return self._shown(asked, path) if asked.done() else None

    def now(self, path, place):
        return self._shown(self._asked(path, place), path)

    @staticmethod
    def _shown(asked, path):
        row = {k: v for k, v in asked.result().items() if k in ('state', 'year', 'author', 'venue', 'title', 'why', 'doi')}
        try:
            row['name'] = new_name(path, row).name
        except Unnamed as reason:
            row.update(name=naming.file_name(row), state='check', refused=str(reason))
        return row

    def close(self):
        self._pool.shutdown(wait=False, cancel_futures=True)
