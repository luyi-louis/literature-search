"""What the tests of the page share: the gestures of a user, the browser that makes them, the server they are made on.

pytest starts the server, with made-up documents and played services (played_server.py); the file of tests, run again by the interpreter
that has Playwright, drives Brave and says what happened, step by step. Each step is one test. Without that interpreter or that browser
everything is skipped, and says why. What would open a window on this computer (/api/open, /api/reveal, /api/listing/reveal) is answered by the driver.
"""
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import traceback
import urllib.parse
import urllib.request

from tools_of_tests import browser, interpreter

ROOT = pathlib.Path(__file__).resolve().parent.parent
DRIVER, BROWSER = interpreter('playwright', 'BIB_TEST_DRIVER'), browser()
STEPS, NOTES = {}, 130
# Thrown inside PDF.js's own worker when a document is closed while it opens: the page knows nothing of it, and the received copy is not edited.
NOISE = 'page: Worker was terminated'


# Counts the questions on their way, for settled().
COUNT = 'window.flying = 0; const real = window.fetch; window.fetch = async (...given) => { window.flying++; try { return await real(...given); } finally { setTimeout(() => { window.flying--; }, 0); } };'


def step(function):
    STEPS[function.__name__] = function
    return function


# ---- the steps, in order, on one page ------------------------------------------------------------------------------------

class Page:
    """Short words for the gestures of a user."""

    def __init__(self, page):
        self.page, self.keys, self.find = page, page.keyboard, page.locator

    def home(self):
        """The field and nothing else."""
        self.view('search')
        for _ in range(2):                                  # the words, then the filters
            self.keys.press('Escape')
        self.at_home()

    def at_home(self):
        self.find('#stage[data-view=home]').wait_for()

    def side(self, entry):
        """An entry of the column."""
        self.settled()
        self.page.click(entry)

    def view(self, name):
        self.side(f'[data-suite-id={name}]')
        self.page.wait_for_timeout(150)

    def type(self, text):
        """Letter by letter, then the answer to the whole."""
        self.page.fill('#q', '')
        self.keys.type(text)
        self.page.wait_for_function('t => { const a = performance.getEntriesByType("resource").at(-1); return document.getElementById("q").value === t && a; }', arg=text)
        self.page.wait_for_load_state('networkidle')
        self.page.wait_for_timeout(250)

    def settled(self):
        """Every answer has come and is drawn."""
        self.page.evaluate('() => new Promise(done => { let still = 0; const look = () => { still = window.flying ? 0 : still + 1; still > 2 ? done() : requestAnimationFrame(look); }; look(); })')

    def until_read(self, documents=None):
        """The index is up to date, and holds this many. (wait_for_function does not wait for a promise.)"""
        for _ in range(300):
            now = self.page.evaluate("() => fetch('/api/start').then(r => r.json())")
            if documents in (None, now['overview']['documents']) and not now['progress']['running']:
                return
            self.page.wait_for_timeout(50)
        raise AssertionError((documents, now['overview']['documents'], now['progress']))

    def chip(self, name, where='.facets'):
        return self.find(f'{where} .chip:has(.name:text-is("{name}"))')

    def count(self, name, where='.facets'):
        return self.chip(name, where).locator('.n').text_content()

    def chip_star(self):
        return self.find('.facets .chip.star')

    def total(self):
        return self.find('.total').text_content()

    def titles(self):
        return self.find('.list .title').all_text_contents()

    def opened(self, act):
        """The document and the page that this opens in the reader, which is left at once."""
        act()
        self.find('#reader').wait_for()
        given = dict(urllib.parse.parse_qsl(self.page.url.partition('#')[2]))
        self.keys.press('Escape')
        self.find('#reader').wait_for(state='hidden')
        return given['read'], int(given['page'])

    def posted(self, address, act):
        with self.page.expect_request(lambda r: r.url.endswith(address)) as told:
            act()
        return told.value.post_data_json

    def focused(self):
        return self.page.evaluate('() => document.activeElement.id || document.activeElement.title')


OPEN = "try { localStorage.getItem('bibliography.suite-side') || localStorage.setItem('bibliography.suite-side', 'open'); } catch (e) { /* about:blank */ }"       # the column unfolded, as a user leaves it


def drive(url, chosen, *scripts):
    """Runs the steps chosen; one line of JSON for each: name, error or null."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(BROWSER), args=['--no-first-run'], ignore_default_args=['--hide-scrollbars'])
        context = browser.new_context(viewport={'width': 1366, 'height': 768}, permissions=['clipboard-read', 'clipboard-write'])
        for script in (COUNT, *scripts):
            context.add_init_script(script)
        page = context.new_page()
        page.set_default_timeout(6000)
        said = []
        page.on('pageerror', lambda e: said.append(f'page: {e}'))
        page.on('response', lambda r: said.append(f'{r.status}: {r.url}') if r.status >= 400 else None)
        page.on('console', lambda m: said.append(f'{m.type}: {m.text}') if m.type in ('error', 'warning') else None)
        for address in ('**/api/open', '**/api/reveal', '**/api/listing/reveal'):
            context.route(address, lambda route: route.fulfill(json={'ok': True}))
        page.goto(url)
        for name, act in STEPS.items():
            if name not in chosen:
                continue
            begun, error = time.monotonic(), None
            try:
                act(Page(page))
            except Exception as e:                          # AssertionError or Playwright's own: said, the next step goes on
                at = next(k for k in reversed(traceback.extract_tb(e.__traceback__)) if k.name == name)
                error = f'line {at.lineno}, {at.line} {type(e).__name__}: {e}'[:900]
                try:                                        # what is on the screen then: the documents are made up
                    error += f' | {page.url} | ' + ' ¦ '.join(page.locator('body').inner_text(timeout=1000).split('\n'))[:900]
                    page.screenshot(path=os.environ['BIB_SHOT']) if os.environ.get('BIB_SHOT') else None
                except Exception as other:
                    error += f' | {other}'[:200]
                page.goto(url)
            print(json.dumps({'step': name, 'error': error, 'console': [s for s in said if s != NOISE], 'seconds': round(time.monotonic() - begun, 2)}), flush=True)
            said.clear()
            if error and os.environ.get('BIB_FIRST_FAULT'):     # to know that a fault is seen, one step is enough
                break
        browser.close()


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def told(file, place, chosen):
    """What the driver said of each step of this file."""
    import pytest

    import small_library
    for needed, what in ((DRIVER, 'a Python with Playwright, BIB_TEST_DRIVER'), (BROWSER, 'a browser, BIB_TEST_BROWSER')):
        if not needed or not os.path.lexists(needed):
            pytest.skip(f'not here: {what}')
    assert small_library.SMALL == NOTES
    port, library = _free_port(), small_library.make(place / 'library')
    env = {**os.environ, 'BIB_PRIVATE': str(place / 'private'), 'BIB_TICKETS': str(place / 'tickets'), 'BIB_LIBRARY': str(library), 'BIB_DOWNLOADS': str(place / 'Papers'), 'XDG_DATA_HOME': str(place / 'share'),
           'PYTHONDONTWRITEBYTECODE': '1', 'BIB_READER': f'{sys.executable} -B {ROOT}/tests/played_reader.py slow'}
    url = f'http://127.0.0.1:{port}/'
    server = subprocess.Popen([sys.executable, '-B', str(ROOT / 'tests/played_server.py'), '--port', str(port), '--no-window'],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        for _ in range(600):
            try:
                with urllib.request.urlopen(f'{url}api/progress', timeout=5) as reply:
                    if json.loads(reply.read())['progress']['ended']:
                        break
            except OSError:
                assert server.poll() is None, server.stderr.read()
            time.sleep(0.1)
        run = subprocess.run([str(DRIVER), '-B', file, url, str(library), *chosen], capture_output=True, text=True, timeout=300)
    finally:
        server.terminate()
        faults = server.communicate(timeout=30)[1]
    lines = {k['step']: k for k in map(json.loads, run.stdout.splitlines())}
    if not lines:
        pytest.skip('the browser does not start: ' + run.stderr.strip()[-400:])
    return {**lines, 'faults': faults, 'driver': run.stderr}


def steps_of(file):
    """The fixture and the tests of a file of steps, for pytest."""
    import pytest

    @pytest.fixture(scope='module', name='told')
    def said(tmp_path_factory, request):
        chosen = [i.callspec.params['name'] for i in request.session.items if i.path == request.path and hasattr(i, 'callspec')]      # with -k, these steps only
        return told(file, tmp_path_factory.mktemp('page'), chosen)

    @pytest.mark.parametrize('name', STEPS)
    def test_step(told, name):
        assert name in told, told['driver'][-600:]
        assert told[name]['error'] is None, told[name]['error']
        assert told[name]['console'] == [], f"the console stays silent: {told[name]['console']}"
        if told[name]['seconds'] > 3:
            print(f"{name}: {told[name]['seconds']} s")

    def test_the_server_never_failed(told):
        assert told['faults'] == ''
    return said, test_step, test_the_server_never_failed
