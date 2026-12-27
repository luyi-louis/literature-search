"""The tickets of this application: the store of a template shared by several applications, under tickets/ (BIB_TICKETS moves it). Without lib/ticketing, none.

lib/ticketing is a received copy, never edited: what this application needs is here, around it. The template's routes check
Host, Origin and the session's token themselves; closing a ticket is the agent's gesture
(`python3 -B lib/ticketing/tickets.py --dir tickets list` on Windows; on Linux its lock needs flock, given below).
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading

from interface import window

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / 'lib' / 'ticketing'
PROJECT, PREFIX, ROUTE = 'Literature Search', 'BIB', '/tickets'
BEFORE = 'Bibliography'           # its name until 1.02.0: a store of then takes the new one
OFFERED = ('bug', 'suggestion')
CONTEXT = ('view', 'state')       # what the page may say with a ticket: the view, and how many documents were shown. Never the words of a search
TO_FILL = re.compile(r'<!-- How to reproduce a defect here.*?-->', re.S)
THIS_PROJECT = """The store of Literature Search (src/interface/server.py). Out of git.

- **Who writes.** The page: *Report*, at the foot of its column. An agent: `lib/ticketing/tickets.py --dir tickets list`, then
  `show`, `done`, `reopen`, `check`.
- **Reproduce.** The context gives the view and how many documents were shown; the words of the search are not in it.
- **Before closing.** `python3 -B tests/run.py --only tests/test_<file>.py`, then the whole suite.
- **Never in git.** The text of a ticket, its context, its attachments: a commit names its short form."""

_guard, _modules = threading.Lock(), None


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module                  # its dataclasses look their module up by name
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def _flock(store):
    """The template locks with Windows' msvcrt; flock keeps the same promise: exclusive, no wait, freed with the process."""
    import fcntl
    store._lock_byte = lambda fd: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    store._unlock_byte = lambda fd: fcntl.flock(fd, fcntl.LOCK_UN)


def template():
    """(tickets.py, tickets_http.py) of the template, loaded once under names of their own."""
    global _modules
    with _guard:
        if _modules is None:
            store = _load('bib_ticketing_store', TEMPLATE / 'tickets.py')
            if os.name != 'nt':
                _flock(store)
            before = sys.modules.get('tickets')
            sys.modules['tickets'] = store      # tickets_http.py says `import tickets`
            try:
                routes = _load('bib_ticketing_http', TEMPLATE / 'tickets_http.py')
            finally:
                if before is None:
                    sys.modules.pop('tickets', None)
                else:
                    sys.modules['tickets'] = before
            _modules = store, routes
        return _modules


def folder(environ=os.environ):
    named = (environ.get('BIB_TICKETS') or '').strip()
    return Path(named) if named else ROOT / 'tickets'


def open_store(place):
    """The store of this folder, made when it is missing; the store of another project is refused."""
    t, _ = template()
    place = Path(place)
    settings = place / 'settings.json'
    if settings.exists():
        read = t.load_settings(place)
        if (read['project'], read['prefix']) == (BEFORE, PREFIX):
            t._atomic_json(settings, json.loads(settings.read_text(encoding='utf-8')) | {'project': PROJECT})
            if (place / 'README.md').is_file():
                (place / 'README.md').write_text((place / 'README.md').read_text(encoding='utf-8').replace(BEFORE, PROJECT), encoding='utf-8')
            read = t.load_settings(place)
        if (read['project'], read['prefix']) != (PROJECT, PREFIX):
            raise t.SettingsError(f"the store of {read['project']!r}, not of {PROJECT!r}")
        missing = [key for key in CONTEXT if key not in read['context']]
        if missing:
            data = json.loads(settings.read_text(encoding='utf-8'))
            data['context'] = list(data.get('context', [])) + missing
            t._atomic_json(settings, data)
    else:
        place.mkdir(parents=True, exist_ok=True)
        t._atomic_json(settings, {'type': t.SETTINGS_TYPE, 'version': t.SETTINGS_VERSION, 'project': PROJECT, 'prefix': PREFIX,
                                  'offered': list(OFFERED), 'context': list(CONTEXT), 'inboxes': [dict(b) for b in t.DEFAULT_INBOXES],
                                  'project_path': 'tickets'})
    readme = place / 'README.md'
    new = not readme.exists()
    t.init(place, PROJECT, PREFIX, 'tickets')
    if new and readme.is_file():
        readme.write_text(TO_FILL.sub(lambda _: THIS_PROJECT, readme.read_text(encoding='utf-8'), count=1), encoding='utf-8')
    return t.Store(place)


def show_folder(path):
    """The file manager on a ticket's file; the path was made by the store from one of its own ids."""
    if os.name == 'nt':
        subprocess.Popen(['explorer', f'/select,{path}'])
    else:
        subprocess.Popen(['xdg-open', str(Path(path).parent)], env=window.environment(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def routes(place, port, opener=show_folder):
    """The template's routes on this store, for the server of this port."""
    store = open_store(place)
    return template()[1].TicketRoutes(store, port, opener=opener, admin=True)


def tags(token):
    """What the page receives at <!--tickets-->: the session's token and the template's window."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,128}', token):
        raise ValueError('a session token is URL-safe base64')
    return (f'<meta name="bib-tickets" content="{token}">\n<link rel="stylesheet" href="/ticketing/report.css">\n'
            '<script src="/ticketing/report.js" defer></script>')
