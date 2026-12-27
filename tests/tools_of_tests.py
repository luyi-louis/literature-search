"""The interpreter and the browser that the tests need, wherever they are on this computer."""
import os
import pathlib
import shutil

BROWSERS = ('brave', 'brave-browser', 'chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable')


def interpreter(package, variable):
    """The Python that has this package: the one named by the variable, else the first of ~/.venvs; None when there is none."""
    if os.environ.get(variable):
        return pathlib.Path(os.environ[variable])
    held = sorted((pathlib.Path.home() / '.venvs').glob(f'*/lib/python3*/site-packages/{package}'))
    return next((p for p in (h.parents[3] / 'bin/python' for h in held) if p.exists()), None)


def browser():
    found = os.environ.get('BIB_TEST_BROWSER') or next(filter(None, map(shutil.which, BROWSERS)), None)
    return pathlib.Path(found) if found else None
