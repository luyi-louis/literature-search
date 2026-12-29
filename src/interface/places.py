"""Folders of this computer: those a person looks for first, and what a folder holds, for the page to choose one. Names only, nothing is opened nor written."""
import os
from pathlib import Path
import re
import string

MOST = 3000                             # folders named at once


class Closed(Exception):
    """Why a folder cannot be looked at, in one sentence for the page."""


def named(kind, home=None):
    """The user's Documents or DOWNLOAD folder: their names follow the language of the desktop on Linux."""
    home = home or Path.home()
    try:
        text = (Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'user-dirs.dirs').read_text('utf-8')
        found = re.search(rf'^XDG_{kind}_DIR="(.+)"', text, re.M)
        folder = Path(found[1].replace('$HOME', str(home))) if found else None
        if folder and folder.is_absolute() and folder != home:
            return folder
    except (OSError, UnicodeError):
        pass
    return home / {'DOCUMENTS': 'Documents', 'DOWNLOAD': 'Downloads'}[kind]


def downloads():
    """Where the PDFs that are fetched go before the user says otherwise: never in a folder of the library."""
    chosen = (os.environ.get('BIB_DOWNLOADS') or '').strip()
    return Path(chosen) if chosen else named('DOWNLOAD') / 'Papers'


def exports():
    """Where a list of the library is written: the user's Downloads, that of the PDFs beside it."""
    return downloads().parent


def first():
    """[(name, path)] of where to begin."""
    home = Path.home()
    found = [('Home', home), ('Documents', named('DOCUMENTS')), ('Downloads', named('DOWNLOAD'))]
    if os.name == 'nt':
        found += [(f'{letter}:', Path(f'{letter}:/')) for letter in string.ascii_uppercase]
    else:
        for mounts in (Path('/media') / home.name, Path('/run/media') / home.name, Path('/mnt'), Path('/Volumes')):
            try:
                found += [(p.name, p) for p in sorted(mounts.iterdir())]
            except OSError:
                pass
    return [(name, path) for name, path in found if path.is_dir()]


def look(path):
    """The folders inside this one, and how many PDFs it holds itself."""
    try:
        folder = Path(path.strip() or Path.home()).expanduser()
        if not folder.is_absolute():
            raise Closed('The whole path of the folder is needed')
        folders, pdfs = [], 0
        with os.scandir(folder) as entries:
            for entry in entries:
                try:
                    if entry.name.startswith('.'):
                        continue
                    if entry.is_dir():
                        folders.append(entry.name.encode('utf-8', 'replace').decode())
                    elif entry.name.lower().endswith('.pdf'):
                        pdfs += 1
                except OSError:
                    pass
    except (OSError, RuntimeError, ValueError):
        raise Closed('No such folder, or it cannot be read') from None
    parent = folder.parent
    return {'path': str(folder), 'parent': str(parent) if parent != folder else None, 'folders': sorted(folders, key=str.casefold)[:MOST], 'pdfs': pdfs,
            'places': [{'name': name, 'path': str(place)} for name, place in first()]}


def within(folder, other):
    """Is this folder the other one, or inside it?"""
    return folder.resolve().is_relative_to(other.resolve())


def besides(folders, chosen=None):
    """[the folder of the fetched PDFs], to be read with those of the library when it is in none of them. The one that the user chose is, even away: its disk will be back."""
    coming = chosen or downloads()
    return [coming] if (chosen or coming.is_dir()) and not any(within(coming, folder) for folder in folders) else []
