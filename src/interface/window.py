"""The application's window: a browser with a profile of its own, without tabs when the browser allows it.

Closing the window ends the browser's process, hence the application. Linux, as measured on Ubuntu 24.04:
a snap browser cannot write a hidden folder of the home, and a program started from VS Code's snap terminal inherits its
libraries. Windows: Chrome, then Edge.
"""
import os
from pathlib import Path
import shutil
import subprocess
import webbrowser

NAME = 'bibliography'                   # of the folder of its profile: the program was called so until 1.02.0
LINUX = ('google-chrome', 'google-chrome-stable', 'microsoft-edge', 'chromium', 'chromium-browser', 'brave', 'brave-browser',
         'firefox')
WINDOWS = (('ProgramFiles', r'Google\Chrome\Application\chrome.exe'), ('ProgramFiles(x86)', r'Google\Chrome\Application\chrome.exe'),
           ('LocalAppData', r'Google\Chrome\Application\chrome.exe'), ('ProgramFiles(x86)', r'Microsoft\Edge\Application\msedge.exe'),
           ('ProgramFiles', r'Microsoft\Edge\Application\msedge.exe'))
QUIET = ('--no-first-run', '--no-default-browser-check', '--disable-background-mode', '--disable-background-networking',
         '--disable-component-update', '--no-pings', '--disable-sync', '--disable-domain-reliability')
VSCODE = '_VSCODE_SNAP_ORIG'


def environment():
    """This process's environment without what VS Code's snap added to it."""
    env = dict(os.environ)
    for key in [k for k in env if k.endswith(VSCODE)]:
        before = env.pop(key)
        if before:
            env[key[:-len(VSCODE)]] = before
        else:
            env.pop(key[:-len(VSCODE)], None)
    return env


def data_folder():
    base = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else os.environ.get('XDG_DATA_HOME')
    return Path(base or Path.home() / '.local' / 'share') / NAME


def browser():
    """(path, profile folder), or None."""
    if os.name == 'nt':
        for variable, rest in WINDOWS:
            path = Path(os.environ.get(variable) or '') / rest
            if os.environ.get(variable) and path.is_file():
                return path, data_folder() / 'window'
        return None
    for name in LINUX:
        snap = Path('/snap/bin') / name
        found = snap if os.path.lexists(snap) else shutil.which(name)
        if found:
            home = Path.home() / 'snap' / name / 'common' / NAME if Path(found) == snap else data_folder()
            return Path(found), home / ('firefox' if name == 'firefox' else 'window')
    return None


def show(url):
    """The window's process, or None when the page went to the default browser."""
    found = browser()
    if found is None:
        webbrowser.open(url)
        return None
    path, profile = found
    profile.mkdir(parents=True, exist_ok=True)
    if path.name == 'firefox':
        command = [str(path), '--new-instance', '--profile', str(profile), url]
    else:
        command = [str(path), f'--app={url}', f'--user-data-dir={profile}', '--class=LiteratureSearch', *QUIET]
    return subprocess.Popen(command, env=environment(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
