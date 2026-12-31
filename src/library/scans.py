"""The scans, whose pages are pictures without a letter, read by another program of this computer: this one reads no picture itself. None is named: nothing is offered.

That program is a command (private/settings.json, `reader`; BIB_READER before it). Two words are added to it: the PDF, and the file where its text goes, with a form feed after each page. Its code is 0 when the
text is there. On its output, one JSON a line, as it goes: {"now": "waits"}, {"now": "works"}; when it does not read, {"refused": "why, in a few words"}. With the only word --look it says whether it can
read now: {"name": "Raspberry Pi", "here": true, "ready": false, "why": "busy", "page_s": 42}, the seconds that a page takes.

    text = read(command, 'scan.pdf')         raises Unread, that says why
    keep('private', sha, text)               the next update of the index takes it in (index.py); it is never to be read again
"""
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import tempfile

FOLDER = 'scans'                                    # in the private folder, one text a document, under its SHA-256


class Unread(Exception):
    """The scan was not read, and why."""


def command(chosen, environ=os.environ):
    """The words of the command, [] when there is none."""
    return shlex.split(environ.get('BIB_READER') or '') or list(chosen)


def _said(line):
    try:
        said = json.loads(line)
    except ValueError:
        return {}
    return said if isinstance(said, dict) else {}


def look(words):
    """What the program says of itself, None when there is none, or when it is not here."""
    if not words:
        return None
    try:
        said = _said(subprocess.run([*words, '--look'], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30).stdout)
    except (OSError, subprocess.SubprocessError):
        return None
    if said.get('here') is not True:
        return None
    pace = said.get('page_s')
    return {'name': str(said.get('name') or 'another program')[:60], 'ready': said.get('ready') is True, 'why': str(said.get('why') or '')[:120], 'page_s': pace if isinstance(pace, (int, float)) and pace > 0 else None}


def read(words, path, told=lambda state: None, started=lambda process: None):
    """The text of a scan. `told`: 'waits', then 'works'; `started` is given the process, which may be terminated: then Unread."""
    if not words:
        raise Unread('no program reads the scans')
    with tempfile.TemporaryDirectory(prefix='scan-') as box:
        text, why = Path(box) / 'text.txt', ''
        try:
            with subprocess.Popen([*words, str(path), str(text)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding='utf-8', errors='replace') as process:
                started(process)
                for line in process.stdout:
                    said = _said(line)
                    if said.get('now') in ('waits', 'works'):
                        told(said['now'])
                    why = str(said.get('refused') or why)[:200]
        except OSError as error:
            raise Unread(f'the program that reads the scans does not start ({error.strerror})') from None
        if process.returncode or not text.is_file():
            raise Unread(why or 'the program that reads the scans failed')
        return text.read_text('utf-8', 'replace')


def _place(private, sha):
    return Path(private) / FOLDER / f'{sha}.txt'


def kept(private, sha):
    """The text kept of this document, or None."""
    try:
        return _place(private, sha).read_text('utf-8')
    except (OSError, UnicodeDecodeError):
        return None


def keep(private, sha, text):
    place = _place(private, sha)
    place.parent.mkdir(parents=True, exist_ok=True)
    beside = place.with_name(f'.{sha}.{secrets.token_hex(4)}')
    try:
        beside.write_text(text, 'utf-8')
        os.replace(beside, place)
    finally:
        beside.unlink(missing_ok=True)
