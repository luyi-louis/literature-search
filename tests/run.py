#!/usr/bin/env python3
"""The single test entry: python3 -B tests/run.py [--list] [--only tests/test_x.py] [-k expression].

Each file runs in a process of its own, six at once at most, two of them with a browser; the longest begin first.
Runs pytest without cache or bytecode, with this interpreter if it has pytest, else with BIB_TEST_PYTHON, or one that ~/.venvs has.
    python3 -m venv ~/.venvs/tests && ~/.venvs/tests/bin/pip install pytest playwright
The page is driven in Brave, or in the browser of BIB_TEST_BROWSER (Chromium, Chrome): without one, or without Playwright, its tests are skipped and say so.
Exit: 0 green, 1 a test failed or none ran, 2 usage or no pytest.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import pathlib
import subprocess
import sys

from tools_of_tests import interpreter

ROOT = pathlib.Path(__file__).resolve().parent.parent
BROWSERS = ('tests/test_page.py', 'tests/test_page_duplicates.py', 'tests/test_page_filters.py', 'tests/test_page_listing.py', 'tests/test_page_names.py', 'tests/test_page_online.py', 'tests/test_page_scans.py', 'tests/test_page_wanted.py', 'tests/test_reader.py')                # two at once, not more, on this computer


def main():
    files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / 'tests').rglob('test_*.py'))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--only', action='append')
    parser.add_argument('-k')
    options = parser.parse_args()
    if options.list:
        print('\n'.join(files))
        return 0
    unknown = [name for name in options.only or [] if name not in files]
    if unknown:
        print('not a test file: ' + ', '.join(unknown), file=sys.stderr)
        return 2
    python = sys.executable if importlib.util.find_spec('pytest') else interpreter('pytest', 'BIB_TEST_PYTHON')
    if not python:
        print(__doc__, file=sys.stderr)
        return 2
    wanted = options.only or files

    def run(name):
        return subprocess.run([str(python), '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', *(['-k', options.k] if options.k else []), name],
                              cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    codes = []
    with ThreadPoolExecutor(2) as browsers, ThreadPoolExecutor(4) as others:
        first = sorted(wanted, key=lambda name: -(ROOT / name).stat().st_size)
        for name, one in [(name, (browsers if name in BROWSERS else others).submit(run, name)) for name in first]:
            print(name, one.result().stdout, sep='\n', end='', flush=True)
            codes.append(one.result().returncode)
    failed = [code for code in codes if code not in (0, 5)]          # 5: none ran in this group, which -k may want
    return 1 if failed or 0 not in codes else 0


if __name__ == '__main__':
    sys.exit(main())
