"""The server: every address, who may ask, the documents and their parts, the update behind the page, what is kept, the tickets, the window.

Each server opens a free port of 127.0.0.1 with a private folder, a library and a ticket store of its own, never the user's.
"""
import datetime
import hashlib
import http.client
import io
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import threading
import time
import types
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pytest

import small_library as small
from services import FREE, Services, alex
from interface import crossref, documents, server, tickets
from interface.server import HOST, Server, part
from library.index import Report

TICKETS = tickets.TEMPLATE.is_dir()                  # the public copy has none


class Client:
    def __init__(self, running):
        self.server, self.port = running, running.port

    def ask(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection(HOST, self.port, timeout=60)
        data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        headers = {k.replace('_', '-'): v for k, v in headers.items()}
        if data is not None:
            headers.setdefault('Content-Type', 'application/json')
        connection.request(method, path, data, {k: v for k, v in headers.items() if v is not None})
        reply = connection.getresponse()
        reply.body = reply.read()
        connection.close()
        return reply

    def get(self, path, /, **given):
        reply = self.ask('GET', path + ('?' + urllib.parse.urlencode(given) if given else ''))
        assert reply.status == 200, (path, reply.status, reply.body)
        return json.loads(reply.body)

    def post(self, path, **body):
        reply = self.ask('POST', path, body)
        assert reply.status == 200, (path, reply.status, reply.body)
        return json.loads(reply.body)

    def read(self, ended=1, seconds=60):
        """Waits for the end of this many updates."""
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            told = self.get('/api/progress')['progress']
            if told['ended'] >= ended and not told['running']:
                assert told['error'] is None, told
                return told
            time.sleep(0.02)
        raise AssertionError(told)

    def settled(self):
        """No update is running any more."""
        while self.get('/api/progress')['progress']['running']:
            time.sleep(0.02)

    def one(self, words):
        """The only document that these words find."""
        found = self.get('/api/search', q=words)
        assert found['total'] == 1, (words, found['total'])
        return found['documents'][0]


def opened(folder, library):
    running = Server(0, folder / 'private', library, folder / 'tickets')
    threading.Thread(target=running.serve_forever, daemon=True).start()
    return running


def closed(running):
    running.shutdown()
    running.server_close()


@pytest.fixture(scope='module')
def library(tmp_path_factory):
    return small.make(tmp_path_factory.mktemp('library') / 'Made up')


@pytest.fixture(scope='module')
def page(tmp_path_factory, library):
    running = opened(tmp_path_factory.mktemp('server'), library)
    running.update()
    client = Client(running)
    client.read()
    yield client
    closed(running)


@pytest.fixture
def fresh(tmp_path):
    """A server of its own, on two documents, not read yet."""
    place = tmp_path / 'library'
    for name in ('B___One/(2001, Joubeau, PTL) First.pdf', 'B___Two/(2002, Kestrel, PTL) Second.pdf'):
        small.tinypdf.write(place / name, [f'Words of {name}'])
    running = opened(tmp_path, place)
    yield Client(running)
    closed(running)


# ---- the page and who may ask ---------------------------------------------------------------------------------------------------

def test_the_page_and_its_policy(page):
    reply = page.ask('GET', '/')
    policy, text = reply.headers['Content-Security-Policy'], reply.body.decode()
    assert reply.status == 200 and "default-src 'none'" in policy and "script-src 'self'" in policy and 'unsafe' not in policy
    assert reply.headers['X-Content-Type-Options'] == 'nosniff' and reply.headers['Cache-Control'] == 'no-store'
    assert '<!--tickets-->' not in text and (not TICKETS or f'<meta name="bib-tickets" content="{page.server.tickets.token}">' in text)
    assert not re.search(r'<script(?![^>]*\bsrc=)|<style|\sstyle=|\son\w+=', text)             # the policy would refuse them
    for address in set(re.findall(r'(?:src|href)="(/[^"]+)"', text)):
        wanted = {'css': 'text/css', 'js': 'text/javascript', 'svg': 'image/svg+xml'}[address.rsplit('.', 1)[1]]
        reply = page.ask('GET', address)
        assert reply.status == 200 and reply.headers['Content-Type'].startswith(wanted), address


def test_pdf_js_is_the_received_one_and_can_build_no_code(page):
    """CVE-2024-4367: without unsafe-eval in the page nor in the worker, whose policy is that of its own answer, no font runs its code (driven in test_reader.py)."""
    place = server.ROOT / 'lib/pdfjs'
    told = json.loads((place / 'MANIFEST.json').read_text(encoding='utf-8'))
    held = {file['path']: file['sha256'] for file in told['files']}
    assert told['version'] == '3.11.174' and set(held) == {p.name for p in place.iterdir()} - {'MANIFEST.json'}
    for name, sha in held.items():
        assert hashlib.sha256((place / name).read_bytes()).hexdigest() == sha, name
    for name in ('pdf.min.js', 'pdf.worker.min.js', 'FoxitSymbol.pfb', 'FoxitDingbats.pfb'):
        reply = page.ask('GET', f'/web/{name}')
        assert reply.status == 200 and hashlib.sha256(reply.body).hexdigest() == held[name]
        policy = dict(part.strip().partition(' ')[::2] for part in reply.headers['Content-Security-Policy'].split(';'))
        assert policy['script-src'] == policy['worker-src'] == "'self'" and policy['default-src'] == "'none'" and 'unsafe' not in str(policy), name
    script = (server.WEB / 'reader.js').read_text(encoding='utf-8')
    assert script.count('getDocument(') == script.count('isEvalSupported: false') == 1, 'one door to PDF.js, and the guard on it'


def test_where_the_words_are_in_a_page(page):
    asked = {'q': 'zoetrope counts', 'text': 'The zoe-\ntrope counts. \U0001d43a, and it counts.'}
    assert page.post('/api/light', **asked) == {'ok': True, 'lit': [[4, 21], [33, 39]], 'best': 0}
    assert page.post('/api/light', q='', text='The zoetrope') == {'ok': True, 'lit': [], 'best': None}
    assert page.post('/api/light', q='a' * 9000, text='x\0\ud800 ' * 9000)['ok']
    for body in ({}, {'q': 'a'}, {'q': 1, 'text': 'a'}, {'q': 'a', 'text': ['a']}):
        assert not page.post('/api/light', **body)['ok']


def test_the_page_never_writes_html():
    """The text of a document enters the page as text only."""
    for file in server.WEB.glob('*.js'):
        assert not re.search(r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|\beval\b|new Function', file.read_text(encoding='utf-8')), file.name


@pytest.mark.parametrize('path', ['/web/../server.py', '/web/%2e%2e/server.py', '/web/..%5cserver.py', '/web/index.html', '/web/', '/server.py',
                                  '/private/settings.json', '/private/index.sqlite3', '/api/nothing', '/web/core.js/', '//etc/passwd', '/thumbs'])
def test_nothing_else_is_served(page, path):
    assert page.ask('GET', path).status == 404


def test_another_host_another_origin_another_site_are_refused(page):
    paper = page.one('zoetrope')['id']
    for method, path in (('GET', '/'), ('GET', '/api/start'), ('GET', f'/file?id={paper}'), ('GET', f'/thumb?id={paper}'), ('POST', '/api/open'), ('GET', '/web/core.js')):
        body = {} if method == 'POST' else None
        for host in ('library.example', f'{HOST}:{page.port + 1}', f'library.example:{page.port}'):
            assert page.ask(method, path, body, Host=host).status == 403
        for origin in ('http://library.example', 'null', f'https://{HOST}:{page.port}', f'http://{HOST}:{page.port + 1}'):
            assert page.ask(method, path, body, Origin=origin).status == 403
        if path != '/':                                                                         # a link to the application, from anywhere
            for site in ('cross-site', 'same-site'):
                assert page.ask(method, path, body, Sec_Fetch_Site=site).status == 403
    assert page.ask('GET', '/', Host=f'localhost:{page.port}', Sec_Fetch_Site='cross-site').status == 200
    assert page.ask('POST', '/api/alive', {}, Origin=f'http://localhost:{page.port}', Sec_Fetch_Site='same-origin').status == 200


def test_a_body_that_is_not_a_json_object(page):
    for body in (b'', b'{', b'\xff', b'[1]', b'3', b'[' * 60000):
        assert page.ask('POST', '/api/star', body).status == 400, body[:9]
    assert page.ask('POST', '/api/star', b'{}', Content_Type='text/plain').status == 415
    assert page.ask('POST', '/api/star', b'{}', Content_Length='x').status == 411
    assert page.ask('POST', '/api/star', b'', Content_Length=str(server.BODY + 1)).status == 413
    assert page.ask('POST', '/api/nothing', {}).status == 404
    for method in ('PUT', 'DELETE', 'PATCH', 'OPTIONS'):
        assert page.ask(method, '/api/star').status == 405


@pytest.mark.skipif(not (server.ROOT / 'project.json').is_file(), reason='the public copy has no card')
def test_the_version_is_the_one_the_card_reads():
    card = json.loads((server.ROOT / 'project.json').read_text(encoding='utf-8'))
    found = re.search(card['version']['pattern'], (server.ROOT / card['version']['source']).read_text(encoding='utf-8'), re.M)
    assert found[1] == server.VERSION and card['ports'] == [server.PORT]


# ---- the search -------------------------------------------------------------------------------------------------------------------

def test_start(page):
    r = page.get('/api/start')
    assert r['ok'] and r['version'] == server.VERSION and r['tickets'] is TICKETS and r['notes'] == [] and r['starred'] == []
    o = r['overview']
    assert (o['documents'], o['files'], o['no_text'], o['unreadable'], o['several']) == (small.SMALL + 5, small.SMALL + 6, 1, 1, 1)
    assert r['library']['here'] and r['progress']['running'] is False


def test_a_search_gives_what_the_index_gives(page):
    r = page.get('/api/search', q='dispersion')
    first = r['documents'][0]
    assert r['total'] == 1 and (first['title'], first['authors'], first['venue'], first['year'], first['kind']) == ('Dispersion of hollow fibres', 'Aldermoor', 'ACP', 2018, 'article')
    for p in first['passages']:
        assert all(p['text'][a:b].lower().startswith('dispersion') for a, b in p['lit']) and p['lit']
    assert {f['value'] for f in r['facets']['kind']} == {'article'} and r['facets']['decade'] == [{'value': 2010, 'count': 1}]


def test_the_filters_and_the_order(page):
    def total(**given):
        return page.get('/api/search', **given)['total']
    assert total(**{'from': 1960, 'to': 1969}) == 20 and total(**{'from': 2018}) == 2 + 2 * 7 and total(folder='C_Archives') == 1
    assert total(state='several') == total(state='no_text') == total(state='unreadable') == total(kind='book') == 1
    years = [d['year'] for d in page.get('/api/search', q='filters', sort='-year', limit=500)['documents']]
    assert len(years) == small.SMALL and years == sorted(years, reverse=True)
    whole = page.get('/api/search', sort='title', limit=500)['documents']
    pieces = [d for offset in range(0, len(whole), 50) for d in page.get('/api/search', sort='title', offset=offset)['documents']]
    assert [d['id'] for d in pieces] == [d['id'] for d in whole] and len(whole) == small.SMALL + 5


@pytest.mark.parametrize('given', [{'from': 'x'}, {'to': '-1'}, {'limit': '0'}, {'limit': '1e9'}, {'offset': '-3'}, {'offset': 'NaN'}])
def test_a_number_that_is_not_one_is_refused_in_a_sentence(page, given, capsys):
    r = page.get('/api/search', **given)
    assert not r['ok'] and 'whole number' in r['message'] and capsys.readouterr().err == ''


@pytest.mark.parametrize('words', ['"', '-', 'a AND', 'NEAR(', '*', 'title:', 'x' * 5000, "'; DROP TABLE document; --", '\x00', '{}:^', '%', '\ud83d\ude00'.encode('utf-16', 'surrogatepass').decode('utf-16')])
def test_any_words_have_an_answer(page, words, capsys):
    assert page.get('/api/search', q=words)['ok'] and capsys.readouterr().err == ''


def test_a_card_and_its_reference(page):
    paper = page.one('zoetrope')
    r = page.get('/api/document', id=paper['id'], q='dispersion')['document']
    assert [p['page'] for p in r['passages']] == [1, 3] and r['places'] == [small.PAPER] and r['pages'] == 4
    text = page.get('/api/bibtex', id=paper['id'])['text']
    assert 'Dispersion of hollow fibres' in text and 'Aldermoor' in text and '2018' in text
    for ident in ('', '0' * 12, '../../x', paper['id'].upper() + 'x'):
        assert not page.get('/api/document', id=ident)['ok'] and not page.get('/api/bibtex', id=ident)['ok']


def test_a_fault_of_the_program_is_said_without_a_trace(page, monkeypatch, capsys):
    def broken(*_, **__):
        raise KeyError('/home/somebody/secret')
    monkeypatch.setattr(page.server.index, 'search', broken)
    r = page.get('/api/search', q='a')
    assert not r['ok'] and 'KeyError' in r['message'] and 'secret' not in r['message'] and 'secret' in capsys.readouterr().err


# ---- the documents ---------------------------------------------------------------------------------------------------------------

def test_a_document_whole(page, library):
    raw, reply = (library / small.PAPER).read_bytes(), page.ask('GET', f"/file?id={page.one('zoetrope')['id']}")
    assert reply.status == 200 and reply.body == raw and reply.headers['Content-Type'] == 'application/pdf' and reply.headers['Accept-Ranges'] == 'bytes'
    policy = reply.headers['Content-Security-Policy']
    assert "default-src 'none'" in policy and "frame-ancestors 'none'" in policy and 'script-src' not in policy
    assert reply.headers['X-Content-Type-Options'] == 'nosniff' and reply.headers['Cache-Control'] == 'no-store' and reply.headers['Cross-Origin-Resource-Policy'] == 'same-origin'
    assert urllib.parse.unquote(reply.headers['Content-Disposition']) == f"inline; filename*=UTF-8''{small.PAPER.rsplit('/', 1)[1]}"


def test_a_document_by_parts(page, library):
    raw, address = (library / small.PAPER).read_bytes(), f"/file?id={page.one('zoetrope')['id']}"
    size = len(raw)
    for asked, piece, where in (('bytes=0-99', raw[:100], f'0-99/{size}'), ('bytes=100-', raw[100:], f'100-{size - 1}/{size}'), ('bytes=-50', raw[-50:], f'{size - 50}-{size - 1}/{size}'),
                                (f'bytes={size - 1}-{size + 900}', raw[-1:], f'{size - 1}-{size - 1}/{size}'), (f'bytes=-{size * 2}', raw, f'0-{size - 1}/{size}')):
        reply = page.ask('GET', address, Range=asked)
        assert (reply.status, reply.body, reply.headers['Content-Range']) == (206, piece, f'bytes {where}'), asked
        assert reply.headers['Content-Length'] == str(len(piece))
    for asked in (f'bytes={size}-', 'bytes=-0'):
        reply = page.ask('GET', address, Range=asked)
        assert reply.status == 416 and reply.headers['Content-Range'] == f'bytes */{size}'
    for asked in ('bytes=5-2', 'bytes=0-1,4-9', 'pages=1-2', 'bytes=a-b', 'bytes=-', 'bytes=' + '9' * 5000 + '-'):
        reply = page.ask('GET', address, Range=asked)
        assert reply.status == 200 and reply.body == raw, asked[:20]
    mark = page.ask('GET', address).headers['ETag']
    assert page.ask('GET', address, Range='bytes=0-9', If_Range=mark).status == 206 and page.ask('GET', address, Range='bytes=0-9', If_Range='"other"').status == 200
    head = page.ask('HEAD', address)
    assert head.status == 200 and head.body == b'' and head.headers['Content-Length'] == str(size)


def test_the_parts_of_an_empty_file():
    assert part(None, 0) is None and part('bytes=0-', 0) is False and part('bytes=-5', 0) is False


@pytest.mark.parametrize('ident', ['', '0' * 12, '..%2F..%2Fetc%2Fpasswd', '/etc/passwd', '%00', 'g' * 12])
def test_a_document_only_by_its_identifier(page, ident):
    for address in ('/file', '/thumb'):
        assert page.ask('GET', f'{address}?id={ident}').status == 404
    assert page.ask('GET', '/file').status == 404 and page.ask('GET', f'/file?path={small.PAPER}'.replace(' ', '%20')).status == 404


def test_a_link_out_of_the_library_is_refused(fresh, tmp_path, monkeypatch):
    outside = small.tinypdf.write(tmp_path / 'outside' / 'secret.pdf', ['Not in the library'])
    library = fresh.server.settings.library
    (library / 'inside.pdf').symlink_to(library / 'B___One/(2001, Joubeau, PTL) First.pdf')
    (library / 'link.pdf').symlink_to(outside)
    (library / 'folder').symlink_to(tmp_path / 'outside')
    shown = []
    monkeypatch.setattr(documents, 'show', lambda *a: shown.append(a))
    monkeypatch.setattr(documents, 'reveal', lambda *a: shown.append(a))
    for name, status in (('inside.pdf', 200), ('link.pdf', 404), ('folder/secret.pdf', 404), ('../outside/secret.pdf', 404), ('nothing.pdf', 404), ('B___One', 404)):
        monkeypatch.setattr(fresh.server.index, 'file', lambda ident, place=None, name=name: library / name)
        assert fresh.ask('GET', '/file?id=0123456789ab').status == status, name
        if status == 404:
            assert fresh.ask('GET', '/thumb?id=0123456789ab').status == 404 and not fresh.post('/api/open', id='0123456789ab')['ok'] and not fresh.post('/api/reveal', id='0123456789ab')['ok']
    assert shown == []


def test_a_name_that_is_no_text(fresh):
    library = os.fsencode(fresh.server.settings.library)
    raw = small.tinypdf.build(['The quagga is alone here'])
    with open(library + b'/caf\xe9 "quoted"\r\nX-Header: 1.pdf', 'wb') as f:
        f.write(raw)
    fresh.server.update()
    fresh.read()
    reply = fresh.ask('GET', f"/file?id={fresh.one('quagga')['id']}")
    assert reply.status == 200 and reply.body == raw and reply.headers['X-Header'] is None and '%0D%0A' in reply.headers['Content-Disposition']


def test_the_picture_of_a_page(page, monkeypatch):
    paper, place = page.one('zoetrope')['id'], page.server.private / 'thumbs'
    reply = page.ask('GET', f'/thumb?id={paper}&page=3')
    assert reply.status == 200 and reply.headers['Content-Type'] == 'image/jpeg' and reply.body[:3] == b'\xff\xd8\xff'
    assert [p.name for p in place.iterdir()] == [f'{paper}-3.jpg']
    monkeypatch.setattr(subprocess, 'run', None)                    # made once
    assert page.ask('GET', f'/thumb?id={paper}&page=3').body == reply.body
    monkeypatch.undo()
    locked = page.one('title:locked')['id']
    for address in (f'/thumb?id={paper}&page=99', f'/thumb?id={locked}'):
        assert page.ask('GET', address).status == 404
    assert page.ask('GET', f'/thumb?id={paper}&page=0').status == 400 and page.ask('GET', f'/thumb?id={paper}&page=x').status == 400
    assert [p.name for p in place.iterdir()] == [f'{paper}-3.jpg']


def test_the_computer_s_viewer_and_the_folder(page, library, monkeypatch):
    seen = []
    monkeypatch.setattr(documents, 'show', lambda path, number: seen.append((path, number)))
    monkeypatch.setattr(documents, 'reveal', lambda path: seen.append(path))
    paper = page.one('zoetrope')['id']
    assert page.post('/api/open', id=paper, page=3) == {'ok': True} and page.post('/api/open', id=paper)['ok'] and page.post('/api/reveal', id=paper)['ok']
    assert seen == [(library / small.PAPER, 3), (library / small.PAPER, 1), library / small.PAPER]
    for wrong in ({}, {'id': None}, {'id': '0' * 12}, {'id': [paper]}, {'id': paper, 'page': 'x'}, {'id': paper, 'page': 0}, {'id': paper, 'page': 1.5}):
        assert not page.post('/api/open', **wrong)['ok'], wrong
    assert len(seen) == 3


def test_the_page_given_to_the_viewers_that_take_one():
    assert documents.viewer('/a b.pdf', 7, 'org.gnome.Evince.desktop') == ['evince', '--page-index=7', '/a b.pdf']
    assert documents.viewer('/a.pdf', 7, 'okularApplication_pdf.desktop') == ['okular', '--page=7', '/a.pdf']
    assert documents.viewer('/a.pdf', 7, '') == documents.viewer('/a.pdf', 7, 'firefox.desktop') == ['xdg-open', '/a.pdf']


# ---- the index behind the page ---------------------------------------------------------------------------------------------------

def test_before_the_first_reading(fresh):
    r = fresh.get('/api/start')
    assert r['ok'] and r['overview']['documents'] == 0 and r['overview']['updated'] is None and fresh.get('/api/search', q='words')['total'] == 0
    assert not (fresh.server.private / 'settings.json').exists()
    assert fresh.post('/api/update')['progress']['running']
    assert fresh.read()['report']['added'] == 2 and fresh.get('/api/search', q='words')['total'] == 2
    assert fresh.post('/api/update')['ok'] and fresh.read(2)['report']['added'] == 0


def test_an_update_followed_then_stopped(fresh, monkeypatch):
    entered = threading.Event()

    def slow(progress, stop):
        progress({'stage': 'read', 'done': 3, 'total': 12})
        entered.set()
        while not stop():
            time.sleep(0.005)
        return server.Index.update(fresh.server.index, None, stop)
    monkeypatch.setattr(fresh.server.index, 'update', slow)
    fresh.post('/api/update')
    assert entered.wait(5)
    told = fresh.get('/api/progress')['progress']
    assert (told['running'], told['stage'], told['done'], told['total']) == (True, 'read', 3, 12)
    fresh.post('/api/update')                                       # one at a time
    assert fresh.post('/api/stop')['ok']
    assert fresh.read()['report']['stopped'] and fresh.get('/api/progress')['progress']['ended'] == 1


def test_a_folder_left_out_during_an_update(fresh, monkeypatch):
    """The update on its way ends first: two at once, and the second would be refused."""
    entered, update = threading.Event(), server.Index.update

    def slow(index, progress, stop):
        def told(state):
            progress(state)
            entered.set()
            time.sleep(0.3)
        return update(index, told, stop)
    monkeypatch.setattr(server.Index, 'update', slow)
    fresh.post('/api/update')
    assert entered.wait(5)
    fresh.post('/api/settings', left_out=['B___Two'])
    assert fresh.read(2)['report']['stopped'] is False and [d['title'] for d in fresh.get('/api/search')['documents']] == ['First']


def test_an_index_held_by_another_program(fresh, monkeypatch):
    def held(*_):
        raise server.Busy
    monkeypatch.setattr(fresh.server.index, 'update', held)
    fresh.post('/api/update')
    fresh.server.updates.thread.join(5)
    assert 'Another program' in fresh.get('/api/progress')['progress']['error']


def test_an_update_that_fails_says_so(fresh, monkeypatch, capsys):
    def broken(*_):
        raise OSError('/home/somebody/secret')
    monkeypatch.setattr(fresh.server.index, 'update', broken)
    fresh.post('/api/update')
    fresh.server.updates.thread.join(5)
    told = fresh.get('/api/progress')['progress']
    assert 'OSError' in told['error'] and 'secret' not in told['error'] and not told['running'] and 'secret' in capsys.readouterr().err


def test_a_library_that_is_not_there(fresh, tmp_path):
    fresh.post('/api/update')
    fresh.read()
    first = fresh.one('first')['id']
    fresh.server.settings.library.rename(tmp_path / 'elsewhere')
    fresh.post('/api/update')
    fresh.read(2)
    r = fresh.get('/api/start')
    assert r['library']['here'] is False and r['overview']['documents'] == 2 and fresh.get('/api/search', q='first')['total'] == 1
    assert fresh.ask('GET', f'/file?id={first}').status == 404 and 'place' in fresh.post('/api/open', id=first)['message']


def test_closing_stops_the_update(tmp_path, library):
    running = opened(tmp_path, library)
    running.update()
    time.sleep(0.2)
    closed(running)
    assert not running.updates.thread.is_alive()


# ---- what the user keeps -----------------------------------------------------------------------------------------------------------

def test_stars(fresh):
    fresh.post('/api/update')
    fresh.read()
    first, second = fresh.one('first')['id'], fresh.one('second')['id']
    assert fresh.post('/api/star', id=first, on=True)['starred'] == [first] and fresh.post('/api/star', id=second, on=True)['starred'] == [first, second]
    assert fresh.post('/api/star', id=first, on=True)['starred'] == [second, first]
    assert [d['id'] for d in fresh.get('/api/search', starred=1, q='second')['documents']] == [second] and fresh.get('/api/search', starred=1)['total'] == 2
    assert fresh.post('/api/star', id=second, on=False)['starred'] == [first] == fresh.get('/api/start')['starred']
    for wrong in ({'id': 'nothing', 'on': True}, {'id': first}, {'id': 3, 'on': True}, {'id': first, 'on': 'yes'}):
        assert not fresh.post('/api/star', **wrong)['ok'], wrong
    kept = server.Settings(fresh.server.private, '/nowhere')
    assert kept.starred == [first] and kept.library == fresh.server.settings.library and kept.note is None


def test_what_is_there_twice_and_what_is_kept(fresh, monkeypatch):
    library, seen = fresh.server.settings.library, []
    monkeypatch.setattr(documents, 'reveal', seen.append)
    first = next(library.rglob('*irst*.pdf'))
    copy = library / 'B___Two/again.pdf'
    copy.write_bytes(first.read_bytes())
    fresh.post('/api/update')
    fresh.read()
    told = fresh.get('/api/duplicates')
    (group,) = told['groups']
    (d,) = group['documents']
    assert told['counts'] == {'file': 1, 'paper': 0, 'kept': 0} and told['files'] == 1 and told['free'] == copy.stat().st_size and len(d['places']) == 2
    for place in d['places']:
        assert fresh.post('/api/reveal', id=d['id'], place=place)['ok'] and seen[-1] == library / place
    for place in ('', 'x', str(first), '../' + d['places'][0], 0, [d['places'][0]]):
        assert not fresh.post('/api/reveal', id=d['id'], place=place)['ok'], place
    assert len(seen) == 2
    assert fresh.get('/api/duplicates', q='second')['total'] == 0 and fresh.get('/api/duplicates', which='paper')['total'] == 0 and not fresh.get('/api/duplicates', which='all')['ok']
    assert fresh.post('/api/duplicates', mark=group['mark'], keep=True) == {'ok': True} == fresh.post('/api/duplicates', mark=group['mark'], keep=True)
    assert fresh.server.settings.kept == [group['mark']] == server.Settings(fresh.server.private, None).kept
    assert fresh.get('/api/duplicates')['total'] == 0 and fresh.get('/api/duplicates', which='kept')['groups'] == [group | {'kinds': ['kept']}]
    for wrong in ({}, {'mark': group['mark']}, {'mark': 'x', 'keep': True}, {'mark': group['mark'] + ' ', 'keep': True}, {'mark': 3, 'keep': True}, {'mark': group['mark'], 'keep': 1}, {'mark': ' '.join([group['mark']] * 7000), 'keep': True}):
        assert not fresh.post('/api/duplicates', **wrong)['ok'], wrong
    assert fresh.post('/api/duplicates', mark=group['mark'], keep=False)['ok'] and fresh.server.settings.kept == [] and fresh.get('/api/duplicates')['total'] == 1


def test_the_folder_of_a_link_is_its_own(fresh, monkeypatch):
    library, seen = fresh.server.settings.library, []
    monkeypatch.setattr(documents, 'reveal', seen.append)
    (library / 'Links').mkdir()
    (library / 'Links/x.pdf').symlink_to(next(library.rglob('*irst*.pdf')))
    fresh.post('/api/update')
    fresh.read()
    d = fresh.one('first')
    assert fresh.post('/api/reveal', id=d['id'], place='Links/x.pdf')['ok'] and seen == [library / 'Links/x.pdf']


def test_an_update_cuts_what_was_kept(fresh):
    library = fresh.server.settings.library
    first = next(library.rglob('*irst*.pdf'))
    for name in ('again.pdf', 'later.pdf'):
        (library / 'B___Two' / name).write_bytes(first.read_bytes())
        fresh.post('/api/update')
        fresh.read(1 if name == 'again.pdf' else 3)
        assert fresh.get('/api/duplicates')['counts'] == {'file': 1, 'paper': 0, 'kept': 0}, 'told, the second time too'
        assert fresh.post('/api/duplicates', mark=fresh.get('/api/duplicates')['groups'][0]['mark'], keep=True)['ok']
        (library / 'B___Two' / name).unlink()
        fresh.post('/api/update')
        fresh.read(2 if name == 'again.pdf' else 4)
        assert fresh.server.settings.kept == [] == server.Settings(fresh.server.private, None).kept


@pytest.fixture
def bin(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'share'))
    return tmp_path / 'share/Trash'


def twice(fresh):
    """The first document in two places: (the file, its copy)."""
    first = fresh.server.index.library / 'B___One/(2001, Joubeau, PTL) First.pdf'
    copy = first.parent.parent / 'B___Two/Copy, « déjà » 100%.pdf'
    shutil.copyfile(first, copy)
    fresh.server.update()
    fresh.settled()
    return first, copy


def test_a_duplicate_goes_to_the_trash_and_comes_back(fresh, bin):
    first, copy = twice(fresh)
    content, (document,) = first.read_bytes(), fresh.get('/api/duplicates')['groups'][0]['documents']
    assert document['places'] == ['B___One/' + first.name, 'B___Two/' + copy.name] and fresh.get('/api/start')['trash'] is True
    for gone, stays in ((copy, first), (first, copy)):
        place = f'{gone.parent.name}/{gone.name}'
        told = fresh.post('/api/trash', id=document['id'], place=place)
        assert told['ok'] and not gone.exists() and stays.read_bytes() == content == (bin / 'files' / gone.name).read_bytes()
        assert fresh.get('/api/duplicates')['total'] == 0, 'before the index knows'
        again = fresh.post('/api/trash', id=document['id'], place=f'{stays.parent.name}/{stays.name}')
        assert not again['ok'] and stays.exists(), 'the last one stays'
        fresh.settled()
        assert fresh.get('/api/document', id=document['id'])['document']['places'] == [f'{stays.parent.name}/{stays.name}']
        assert fresh.post('/api/restore', undo=told['undo']) == {'ok': True} and gone.read_bytes() == content and not any((bin / 'files').iterdir())
        assert not fresh.post('/api/restore', undo=told['undo'])['ok'] and gone.exists()
        fresh.settled()
        assert fresh.get('/api/duplicates')['total'] == 1


def test_only_a_file_whose_copy_is_there_now_goes_to_the_trash(fresh, bin, monkeypatch):
    first, copy = twice(fresh)
    content, id = first.read_bytes(), fresh.get('/api/duplicates')['groups'][0]['documents'][0]['id']
    monkeypatch.setattr(fresh.server, 'update', lambda: None)               # the index knows nothing of what follows
    here = {'id': id, 'place': 'B___One/' + first.name}
    alone = fresh.one('second')
    for wrong in ({}, {'id': id}, {'place': here['place']}, {'id': 7, 'place': here['place']}, {'id': id, 'place': None}, {'id': id, 'place': 'B___One'}, {'id': id, 'place': '../' + first.name}, {'id': id, 'place': str(first)},
                  {'id': alone['id'], 'place': alone['places'][0]}, {'id': alone['id'], 'place': here['place']}):
        assert not fresh.post('/api/trash', **wrong)['ok'], wrong
    copy.write_bytes(content + b'\n% another content')
    assert fresh.post('/api/trash', **here) == {'ok': False, 'message': 'No other copy is there now: it stays'}
    first.write_bytes(content + b'\n% another content')
    copy.write_bytes(content)
    assert fresh.post('/api/trash', **here) == {'ok': False, 'message': 'This file has changed: it stays'}
    first.write_bytes(content)
    copy.unlink()
    copy.symlink_to(first)
    assert not fresh.post('/api/trash', **here)['ok'], 'a link is no copy'
    copy.unlink()
    assert not fresh.post('/api/trash', **here)['ok'] and first.read_bytes() == content and not bin.exists()
    assert fresh.post('/api/trash', id=id, place='B___Two/' + copy.name) == {'ok': False, 'message': 'This file is no longer there'}


def test_two_presses_at_once_leave_one(fresh, bin):
    first, copy = twice(fresh)
    id = fresh.get('/api/duplicates')['groups'][0]['documents'][0]['id']
    with ThreadPoolExecutor(8) as pool:
        told = list(pool.map(lambda place: fresh.post('/api/trash', id=id, place=place)['ok'], ['B___One/' + first.name, 'B___Two/' + copy.name] * 4))
    assert told.count(True) == 1 and first.exists() + copy.exists() == 1 and len(list((bin / 'files').iterdir())) == 1


def test_one_of_two_files_of_a_paper_goes_to_the_trash(fresh, bin):
    library = fresh.server.index.library
    for name, more in (('one.pdf', ''), ('other.pdf', 'Downloaded yesterday')):
        small.tinypdf.write(library / name, ['\n'.join([*(f'{a} {b}' for a in 'river mountain garden window letter morning candle shadow'.split() for b in 'quincunx prism lantern quarter glass beam number loss'.split()), more])])
    fresh.server.update()
    fresh.settled()
    (group,) = fresh.get('/api/duplicates')['groups']
    assert group['kinds'] == ['paper'] and len(group['documents']) == 2
    chosen = next(d for d in group['documents'] if d['places'] == ['other.pdf'])
    assert fresh.post('/api/trash', id=chosen['id'], place='other.pdf')['ok'] and (library / 'one.pdf').exists() and not (library / 'other.pdf').exists()


def test_a_trash_that_cannot_be_leaves_the_file(fresh):
    first, copy = twice(fresh)
    told = fresh.post('/api/trash', id=fresh.get('/api/duplicates')['groups'][0]['documents'][0]['id'], place='B___One/' + first.name)
    assert not told['ok'] and told['message'].startswith('It could not go to the trash (') and first.exists() and copy.exists()


def test_a_group_that_grew_replaces_the_one_that_was_kept(fresh):
    a, b = 'a' * 12, 'b' * 12
    kept = fresh.server.settings
    kept.keep(f'{a}*2', True)
    kept.keep(f'{b}*2', True)
    kept.keep(f'{a}*3', True)
    assert kept.kept == [f'{b}*2', f'{a}*3']
    kept.keep(f'{a}*2', False)
    assert kept.kept == [f'{b}*2'], 'no longer kept: with what covers it'


def test_the_folders_of_the_library(fresh, tmp_path):
    fresh.post('/api/update')
    fresh.read()
    first, other = str(fresh.server.settings.library), str(tmp_path / 'other')
    r = fresh.get('/api/settings')
    assert r['tops'] == [{'value': 'B___One', 'count': 1, 'shut': None}, {'value': 'B___Two', 'count': 1, 'shut': None}] and r['left_out'] == [] and r['folders'] == [{'path': first, 'here': True}]
    assert fresh.post('/api/settings', left_out=['B___Two'])['left_out'] == ['B___Two']
    fresh.read(2)
    assert fresh.get('/api/search')['total'] == 1 and [f['value'] for f in fresh.get('/api/settings')['tops']] == ['B___One', 'B___Two']
    small.tinypdf.write(tmp_path / 'other' / 'Third.pdf', ['Elsewhere'])
    look = lambda *folders: fresh.post('/api/settings', folders=[*folders], look=True)
    assert look(other)['leaves'] == 1 and look(first)['leaves'] == look(first, other)['leaves'] == look(other, first)['leaves'] == 0 and look()['leaves'] == 1
    assert look(str(tmp_path / 'none'))['message'] == 'No such folder' and fresh.get('/api/progress')['progress']['ended'] == 2
    r = fresh.post('/api/settings', folders=[first, f' {other} '])
    assert r['folders'] == [{'path': first, 'here': True}, {'path': other, 'here': True}] and r['library'] == {'path': f'{first} · {other}', 'here': True, 'chosen': True}
    fresh.read(3)
    (third,) = fresh.get('/api/search', q='elsewhere')['documents']
    assert third['folder'] == other and fresh.get('/api/search')['total'] == 2 and fresh.ask('GET', f"/file?id={third['id']}").body[:5] == b'%PDF-'
    fresh.post('/api/settings', folders=[other], left_out=[])
    fresh.read(4)
    assert [d['path'] for d in fresh.get('/api/search')['documents']] == ['Third.pdf']
    (tmp_path / 'other/inside').mkdir()
    for wrong in ([str(tmp_path / 'none')], ['other'], [''], [3], [str(tmp_path / 'private')], [other, other], [other, f'{other}/inside'], [f'{other}/inside', other], 'other', [other] * 60):
        assert not fresh.post('/api/settings', folders=wrong)['ok'], wrong
    for wrong in ({'left_out': 'B___One'}, {'left_out': [1]}, {'downloads': str(tmp_path / 'none')}, {'downloads': str(tmp_path)}, {'not_asked': 'hal'}, {'colour': 'red'}):
        assert not fresh.post('/api/settings', **wrong)['ok'], wrong
    assert fresh.get('/api/progress')['progress']['ended'] == 4
    assert fresh.post('/api/settings', folders=[str(tmp_path)], look=True)['ok'], 'a home that holds the application is a folder like another'
    assert fresh.post('/api/settings', folders=[])['library'] == {'path': '', 'here': False, 'chosen': False}


def test_what_was_left_out_of_the_first_folder_is_not_left_out_of_the_next(fresh, tmp_path):
    other = tmp_path / 'other'
    small.tinypdf.write(other / 'B___Two/Third.pdf', ['Elsewhere'])
    fresh.post('/api/settings', folders=[str(fresh.server.settings.library), str(other)])
    fresh.read()
    fresh.post('/api/settings', left_out=['B___Two'])
    fresh.read(2)
    leaves = fresh.post('/api/settings', folders=[str(other)], look=True)['leaves']
    assert fresh.get('/api/search')['total'] == 2 and leaves == 1
    assert fresh.post('/api/settings', folders=[str(other)])['left_out'] == []
    fresh.read(3)
    assert [d['path'] for d in fresh.get('/api/search')['documents']] == ['B___Two/Third.pdf']


@pytest.mark.skipif(os.name == 'nt', reason='links of Linux')
def test_the_folders_that_are_not_read_are_said_so(fresh, tmp_path):
    first = fresh.server.settings.library
    for name in ('private', 'sandboxes in physics'):
        small.tinypdf.write(first / name / 'a.pdf', [name])
    (first / 'Linked').symlink_to(tmp_path)
    tops = {t['value']: t['shut'] for t in fresh.get('/api/settings')['tops']}
    assert tops['private'] and 'link' in tops['Linked'] and tops['sandboxes in physics'] is None and tops['B___One'] is None
    fresh.post('/api/update')
    fresh.read()
    assert fresh.get('/api/search', q='sandboxes')['total'] == 1


def test_the_folder_of_the_downloads_beside_the_library(fresh, tmp_path):
    first, papers = fresh.server.settings.library, tmp_path / 'disk/Papers'
    small.tinypdf.write(papers / 'Fetched.pdf', ['Elsewhere'])
    small.tinypdf.write(papers / 'inside/Other.pdf', ['Farther'])
    assert 'twice' in fresh.post('/api/settings', downloads=str(first.parent))['message']
    fresh.post('/api/settings', downloads=str(papers))
    fresh.read()
    assert fresh.get('/api/search')['total'] == 4 and fresh.post('/api/settings', folders=[str(first)], look=True)['leaves'] == 0
    assert 'read already' in fresh.post('/api/settings', folders=[str(first), str(papers / 'inside')])['message']
    papers.parent.rename(tmp_path / 'unplugged')                    # the program starts without that disk
    again = Server(0, fresh.server.private, first, tmp_path / 'tickets')
    threading.Thread(target=again.serve_forever, daemon=True).start()
    try:
        client = Client(again)
        client.post('/api/update')
        client.read()
        assert client.get('/api/search')['total'] == 4
        (tmp_path / 'unplugged').rename(papers.parent)
        client.post('/api/update')
        client.read(2)
        assert client.get('/api/search')['total'] == 4 and client.server.file(client.one('elsewhere')['id'])
    finally:
        closed(again)


def test_a_reading_that_begins_ends_the_one_before(fresh, monkeypatch):
    begun, stops = threading.Event(), []

    def slow(progress, stop):
        stops.append(stop)
        begun.set()
        while not stop():
            time.sleep(0.01)
        return Report(stopped=True)
    monkeypatch.setattr(fresh.server.index, 'update', slow)
    fresh.server.update()
    begun.wait(5)
    begun.clear()
    fresh.server.update()                                           # a PDF has just been fetched
    assert begun.wait(5) and len(stops) == 2 and stops[0]() and not stops[1]() and fresh.get('/api/progress')['progress']['running']
    fresh.post('/api/stop')
    fresh.read(2)


def test_a_folder_that_went_away_stays_in_the_list(fresh, tmp_path):
    first, other = str(fresh.server.settings.library), tmp_path / 'other'
    small.tinypdf.write(other / 'Third.pdf', ['Elsewhere'])
    fresh.post('/api/settings', folders=[first, str(other)])
    fresh.read()
    other.rename(tmp_path / 'away')
    small.tinypdf.write(tmp_path / 'more/Fourth.pdf', ['Farther'])
    r = fresh.post('/api/settings', folders=[first, str(other), str(tmp_path / 'more')])
    assert r['ok'] and [f['here'] for f in r['folders']] == [True, False, True] and r['library']['here']
    fresh.read(2)
    assert fresh.get('/api/search')['total'] == 4


def test_the_folders_of_this_computer(fresh, tmp_path, monkeypatch):
    for name in ('Zebra', 'apple', '.hidden'):
        (tmp_path / 'home' / name).mkdir(parents=True)
    small.tinypdf.write(tmp_path / 'home/a.pdf', ['A'])
    r = fresh.get('/api/folders', path=str(tmp_path / 'home'))
    assert (r['folders'], r['pdfs'], r['parent'], r['path']) == (['apple', 'Zebra'], 1, str(tmp_path), str(tmp_path / 'home'))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'home/.config'))
    (tmp_path / 'home/.config').mkdir()
    (tmp_path / 'home/.config/user-dirs.dirs').write_text('XDG_DOWNLOAD_DIR="$HOME/apple"\nXDG_DOCUMENTS_DIR="$HOME/"\n')
    r = fresh.get('/api/folders')
    assert r['path'] == str(tmp_path / 'home') and [p for p in r['places'] if str(tmp_path) in p['path']] == [{'name': 'Home', 'path': str(tmp_path / 'home')}, {'name': 'Downloads', 'path': str(tmp_path / 'home/apple')}]
    for wrong in ('nowhere', str(tmp_path / 'none'), str(tmp_path / 'home/a.pdf'), '/tmp/\0', '~nobody-of-this-name'):
        assert not fresh.get('/api/folders', path=wrong)['ok'], wrong
    assert fresh.get('/api/folders', path='/')['parent'] is None


def test_without_a_folder_the_application_starts_and_asks_for_one(tmp_path):
    running = opened(tmp_path, None)
    client = Client(running)
    try:
        assert client.get('/api/start')['library'] == {'path': '', 'here': False, 'chosen': False}
        running.update()
        assert client.read()['error'] is None and client.get('/api/search')['total'] == 0
        small.tinypdf.write(tmp_path / 'mine/a.pdf', ['Words'])
        client.post('/api/settings', folders=[str(tmp_path / 'mine')])
        client.read(2)
        assert client.get('/api/search', q='words')['total'] == 1
    finally:
        closed(running)


def test_settings_that_cannot_be_read_are_set_aside(tmp_path):
    place = tmp_path / 'private'
    place.mkdir()
    for text in ('{', '[]', '{"schema": "other"}', '[' * 100000):
        (place / 'settings.json').write_text(text)
        kept = server.Settings(place, '/nowhere')
        (aside,) = place.glob('settings.broken-*.json')
        assert aside.name in kept.note and aside.read_text() == text and kept.starred == [] and str(kept.library) == '/nowhere'
        aside.unlink()


def test_settings_that_cannot_be_written(fresh):
    fresh.post('/api/update')
    fresh.read()
    first = fresh.one('first')['id']
    fresh.server.settings.path = fresh.server.private / 'index.sqlite3' / 'settings.json'
    r = fresh.post('/api/star', id=first, on=True)
    assert not r['ok'] and 'Nothing kept' in r['message'] and fresh.get('/api/start')['starred'] == []


def test_the_library_is_only_read(page, library):
    """Sizes, dates and names, before and after every address has been asked."""
    def state():
        return sorted((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in library.rglob('*'))
    before = state()
    paper = page.one('zoetrope')['id']
    for address in (f'/file?id={paper}', f'/thumb?id={paper}&page=2', f'/api/document?id={paper}&q=fibre', f'/api/bibtex?id={paper}', '/api/settings', '/api/start'):
        assert page.ask('GET', address).status == 200
    page.post('/api/star', id=paper, on=True)
    page.post('/api/star', id=paper, on=False)
    ended = page.get('/api/progress')['progress']['ended']
    page.post('/api/update')
    page.read(ended + 1)
    assert state() == before


# ---- what goes wrong ---------------------------------------------------------------------------------------------------------------

def height_and_width(jpeg):
    """From the frame header of a baseline or progressive JPEG."""
    place = next(m.start() for m in re.finditer(rb'\xff[\xc0\xc2]\x00\x11\x08', jpeg))
    return tuple(int.from_bytes(jpeg[place + n:place + n + 2]) for n in (5, 7))


def test_the_picture_follows_its_document(fresh):
    fresh.post('/api/update')
    fresh.read()
    first = fresh.one('title:first')['id']
    before = fresh.ask('GET', f'/thumb?id={first}')
    assert 'no-cache' in before.headers['Cache-Control'] and height_and_width(before.body)[0] == documents.SIDE
    again = fresh.ask('GET', f'/thumb?id={first}', If_None_Match=before.headers['ETag'])
    assert (again.status, again.body) == (304, b'')
    small.tinypdf.write(fresh.server.settings.library / 'B___One/(2001, Joubeau, PTL) First.pdf', ['Other words\n' * 30])
    fresh.post('/api/update')
    fresh.read(2)
    assert fresh.one('title:first')['id'] == first
    after = fresh.ask('GET', f'/thumb?id={first}', If_None_Match=before.headers['ETag'])
    assert after.status == 200 and after.body != before.body and len(list((fresh.server.private / 'thumbs').iterdir())) == 1


def test_the_picture_of_a_very_long_page_stays_small(fresh):
    raw = small.tinypdf.build(['A poster']).replace(b'/MediaBox [0 0 595 842]', b'/MediaBox [0 0 60 9999]')
    (fresh.server.settings.library / 'poster.pdf').write_bytes(raw)
    fresh.post('/api/update')
    fresh.read()
    reply = fresh.ask('GET', f"/thumb?id={fresh.one('title:poster')['id']}")
    assert reply.status == 200 and max(height_and_width(reply.body)) == documents.SIDE


def test_no_picture_when_nothing_can_be_written(fresh):
    fresh.post('/api/update')
    fresh.read()
    first = fresh.one('title:first')['id']
    fresh.server.private.chmod(0o555)
    try:
        assert fresh.ask('GET', f'/thumb?id={first}').status == 404
    finally:
        fresh.server.private.chmod(0o755)


def test_an_address_that_is_none(page):
    for method in ('GET', 'POST'):
        with socket.create_connection((HOST, page.port), 5) as line:
            line.sendall(f'{method} http://[ HTTP/1.0\r\nHost: {HOST}:{page.port}\r\n\r\n'.encode())
            assert b' 400 ' in line.recv(100)


def test_an_order_that_is_none_is_refused_in_a_sentence(page, capsys):
    r = page.get('/api/search', sort='size')
    assert not r['ok'] and r['message'] == 'No such order' and not page.post('/api/star', id='\ud800', on=True)['ok'] and not page.post('/api/star', id='\ud800', on=False)['ok']
    assert capsys.readouterr().err == ''


def test_a_folder_that_is_none_is_refused_in_a_sentence(fresh, capsys):
    for wrong in ('/' + 'x' * 5000, '~nobody-of-this-name/library', '/tmp/\0', '/dev/null/x'):
        assert fresh.post('/api/settings', folders=[wrong])['message'] == 'No such folder', wrong[:9]
    assert capsys.readouterr().err == ''


def test_an_empty_folder_is_a_disk_away_and_one_without_a_pdf_says_so(fresh, tmp_path):
    library = fresh.server.settings.library
    fresh.post('/api/update')
    fresh.read()
    library.rename(tmp_path / 'away')
    library.mkdir()
    assert fresh.get('/api/progress')['library']['here'] is False
    (library / 'notes.txt').write_text('no PDF')
    fresh.post('/api/update')
    fresh.server.updates.thread.join(10)
    told = fresh.get('/api/progress')
    assert told['library']['here'] and 'No PDF in the library' in told['progress']['error'] and fresh.get('/api/search')['total'] == 2


def test_two_windows_lose_no_star(fresh):
    fresh.post('/api/update')
    fresh.read()
    first, second = fresh.one('title:first')['id'], fresh.one('title:second')['id']
    other = server.Settings(fresh.server.private, fresh.server.settings.library)
    fresh.post('/api/star', id=first, on=True)
    other.star(second, True)
    assert other.starred == [first, second] and fresh.post('/api/star', id=first, on=False)['starred'] == [second]
    other.change(left_out=['B___Two'])
    fresh.post('/api/star', id=first, on=True)
    assert server.Settings(fresh.server.private, '/nowhere').left_out == ['B___Two'] and fresh.server.settings.left_out == []      # its own choice stays until it starts again


def test_a_damaged_index_is_said_and_made_again(fresh):
    fresh.post('/api/update')
    fresh.read()
    index = fresh.server.index
    index.close()
    with open(index.place / 'index.sqlite3', 'r+b') as file:
        size = file.seek(0, 2)
        file.seek(4096)
        file.write(b'\xa5' * (size - 4096))
    r = fresh.get('/api/search', q='first')
    assert not r['ok'] and 'being made again' in r['message']
    assert fresh.read(2)['report']['added'] == 2 and fresh.one('title:first')


def test_the_settings_changed_many_times_leave_no_file_open(fresh):
    fresh.post('/api/update')
    fresh.read()
    held = []
    for turn in range(6):
        fresh.post('/api/settings', left_out=['B___Two'] if turn % 2 else [])
        fresh.read(turn + 2)
        fresh.get('/api/search', q='words')
        held.append(sum('index.sqlite3' in os.readlink(f) for f in open_files()))
    assert held[-1] <= held[0] + 1


def open_files():
    for name in os.listdir('/proc/self/fd'):
        try:
            os.readlink(f'/proc/self/fd/{name}')
        except OSError:
            continue
        yield f'/proc/self/fd/{name}'


def test_what_the_facets_count_can_be_asked(page, library):
    paper, scan = page.one('zoetrope')['id'], page.one('author:carrow')['id']
    page.post('/api/star', id=paper, on=True)
    page.post('/api/star', id=scan, on=True)
    try:
        facets = page.get('/api/search')['facets']
        assert facets['starred'] == [{'value': True, 'count': 2}] and {f['value']: f['count'] for f in facets['state']} == {'no_text': 1, 'unreadable': 1, 'several': 1}
        assert page.get('/api/search', q='dispersion')['facets']['starred'] == [{'value': True, 'count': 1}] and page.get('/api/search', q='filters')['facets']['starred'] == []
    finally:
        page.post('/api/star', id=paper, on=False)
        page.post('/api/star', id=scan, on=False)
    assert page.get('/api/search', **{'from': 'none'})['total'] == 1 == {f['value']: f['count'] for f in facets['decade']}[None]


def test_the_files_that_are_in_no_folder(fresh):
    small.tinypdf.write(fresh.server.settings.library / 'loose.pdf', ['A loose sheet'])
    fresh.post('/api/update')
    fresh.read()
    assert {'value': '', 'count': 1} in fresh.get('/api/search')['facets']['folder'] and [d['title'] for d in fresh.get('/api/search', folder='/')['documents']] == ['loose']


# ---- the tickets -------------------------------------------------------------------------------------------------------------------

with_tickets = pytest.mark.skipif(not TICKETS, reason='without the template of the tickets')


@with_tickets
def test_the_ticket_routes_want_the_token(page):
    token = {'X_Ticket_Token': page.server.tickets.token}
    assert page.ask('GET', '/tickets').status == 403 and page.ask('GET', '/tickets', Host='library.example', **token).status == 403
    assert page.ask('POST', '/tickets', {}, Origin='http://library.example', **token).status == 403
    assert json.loads(page.ask('GET', '/tickets', **token).body)['project'] == 'Literature Search'


@with_tickets
def test_a_ticket_is_filed_and_listed(page):
    t, _ = tickets.template()
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    ident = t.mint_id('BIB', 'bug', now)
    draft = {'type': 'ticket-draft', 'version': 1, 'project': 'Literature Search', 'id': ident, 'category': 'bug', 'text': 'The list stays empty.',
             'created_at': now.isoformat(), 'app_version': server.VERSION, 'context': {'view': 'search', 'state': '3 documents'}}
    token = {'X_Ticket_Token': page.server.tickets.token}
    assert page.ask('POST', '/tickets', draft, **token).status in (200, 201)
    assert [k['id'] for k in json.loads(page.ask('GET', '/tickets', **token).body)['tickets']] == [ident]


@with_tickets
def test_a_store_of_the_name_before_takes_the_new_one(tmp_path):
    t, _ = tickets.template()
    store = tickets.open_store(tmp_path / 'tickets')
    settings, readme = tmp_path / 'tickets/settings.json', tmp_path / 'tickets/README.md'
    for file in (settings, readme):
        file.write_text(file.read_text('utf-8').replace('Literature Search', 'Bibliography'), 'utf-8')
    assert store.project == 'Literature Search' and tickets.open_store(tmp_path / 'tickets').project == 'Literature Search'
    assert t.load_settings(tmp_path / 'tickets')['project'] == 'Literature Search' and 'Bibliography' not in readme.read_text('utf-8') and '# Tickets of Literature Search' in readme.read_text('utf-8')
    settings.write_text(settings.read_text('utf-8').replace('Literature Search', 'Another'), 'utf-8')
    with pytest.raises(t.SettingsError):
        tickets.open_store(tmp_path / 'tickets')


def test_without_the_template_there_is_no_report_and_nothing_is_said(tmp_path, library, monkeypatch):
    monkeypatch.setattr(tickets, 'TEMPLATE', tmp_path / 'none')
    running = opened(tmp_path, library)
    try:
        page = Client(running)
        start = page.get('/api/start')
        assert start['tickets'] is False and start['notes'] == [] and not (tmp_path / 'tickets').exists()
        assert 'bib-tickets' not in page.ask('GET', '/').body.decode() and page.ask('GET', '/tickets').status == 404
    finally:
        closed(running)


@with_tickets
def test_without_a_ticket_store_the_application_starts_and_says_so(tmp_path, library):
    (tmp_path / 'tickets').write_text('a file where the folder should be')
    running = opened(tmp_path, library)
    try:
        page = Client(running)
        start = page.get('/api/start')
        assert start['tickets'] is False and 'No tickets' in start['notes'][0]
        assert 'bib-tickets' not in page.ask('GET', '/').body.decode() and page.ask('GET', '/tickets').status == 404
    finally:
        closed(running)


# ---- the window, already running, the port ----------------------------------------------------------------------------------------

def test_already_running(page, monkeypatch, capsys):
    shown = []
    monkeypatch.setattr(server.window, 'show', shown.append)
    assert server.already(page.port) and server.main(['--port', str(page.port)]) == 0
    assert shown == [f'http://{HOST}:{page.port}/'] and 'Already running' in capsys.readouterr().out


def test_a_port_held_by_another_program(capsys):
    with socket.socket() as other:
        other.bind((HOST, 0))
        other.listen()
        port = other.getsockname()[1]
        threading.Thread(target=lambda: other.accept()[0].close(), daemon=True).start()
        assert not server.already(port) and server.main(['--port', str(port), '--no-window']) == 1
    assert 'cannot be used' in capsys.readouterr().err


def test_closing_the_window_stops_everything(tmp_path, library, monkeypatch):
    for name, place in (('BIB_PRIVATE', tmp_path / 'private'), ('BIB_TICKETS', tmp_path / 'tickets'), ('BIB_LIBRARY', library)):
        monkeypatch.setenv(name, str(place))
    with socket.socket() as s:
        s.bind((HOST, 0))
        port = s.getsockname()[1]
    clock, alive = [0.0], []

    class Browser:
        polls = 0

        def poll(self):
            alive.append(server.already(port))
            Browser.polls += 1
            return None if Browser.polls < 4 else 0
    monkeypatch.setattr(server.window, 'show', lambda url: Browser())
    monkeypatch.setattr(server, 'time', types.SimpleNamespace(monotonic=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + 10 * s)))
    assert server.main(['--port', str(port)]) == 0
    assert alive == [True] * 4 and not server.already(port) and (tmp_path / 'private').is_dir()


@pytest.mark.parametrize('handed_over', [True, False])
def test_a_page_in_another_window_is_followed_until_it_is_silent(monkeypatch, handed_over):
    clock, running = [0.0], types.SimpleNamespace(seen=0.0)

    def sleep(seconds):
        clock[0] += seconds
        if clock[0] < 200:                                              # the page gives a sign for 200 s, then goes
            running.seen = clock[0]
    monkeypatch.setattr(server, 'time', types.SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    server.wait(running, types.SimpleNamespace(poll=lambda: 0) if handed_over else None)
    assert 199 <= clock[0] - server.SILENCE < 201


def test_the_page_gives_a_sign(page):
    page.server.seen = 0
    assert page.post('/api/alive')['ok'] and page.server.seen > 0


# ---- references: the user's own .bib files

def test_a_bib_file_of_the_user_is_read_and_never_written(page, tmp_path):
    mine, paper = tmp_path / 'mine.bib', page.one('zoetrope')
    mine.write_text('@article{Q-Aldermoor2018-HF, author={Quentin Aldermoor and Zoe Tarn}, title={%s}, journal={J. Light. Tech.}, volume={36}, year={2018}}' % paper['title'], 'utf-8')
    before = mine.read_bytes(), mine.stat().st_mtime_ns
    alone = page.get('/api/bibtex', id=paper['id'])
    assert 'only the first author is known' in alone['notes'] and page.get('/api/references')['files'] == []
    assert page.post('/api/references', files=[str(mine)])['files'] == [{'path': str(mine), 'here': True}]
    known = page.get('/api/bibtex', id=paper['id'])
    assert known['text'].startswith('@article{Q-Aldermoor2018-HF,') and 'Aldermoor, Quentin and Tarn, Zoe' in known['text'] and 'only the first author is known' not in known['notes']
    copy = page.post('/api/references', standard=str(mine))
    assert (copy['entries'], copy['to_see']) == (1, 1) and copy['text'].startswith('% pages missing\n@article{Q-Aldermoor2018-HF,')
    assert (mine.read_bytes(), mine.stat().st_mtime_ns) == before
    for body in ({'files': ['relative.bib']}, {'files': [str(tmp_path / 'none.bib')]}, {'files': 'x'}, {'files': [1]}, {'standard': '/etc/passwd'}, {'files': ['/etc/passwd']}):
        assert not page.post('/api/references', **body)['ok']
    assert page.post('/api/references', files=[])['files'] == []


# ---- Crossref: asked at a press only, and only of the DOI. No test goes there.

@pytest.fixture
def paper(page, monkeypatch, request):
    document, doi = page.server.index.document, f'10.1000/{abs(hash(request.node.name))}'
    monkeypatch.setattr(page.server.index, 'document', lambda *given: (found := document(*given)) and {**found, 'doi': doi})
    return {**page.one('zoetrope'), 'doi': doi}


def test_crossref_completes_a_reference_and_is_asked_once(page, paper, monkeypatch):
    asked = []
    work = {'type': 'journal-article', 'title': [paper['title']], 'container-title': ['Optics Express'], 'volume': '31', 'issue': '2', 'page': '10-20', 'issued': {'date-parts': [[2018]]},
            'author': [{'given': 'Quentin', 'family': 'Aldermoor'}, {'given': 'Zoe', 'family': 'Tarn'}]}

    def fetch(what):
        asked.append(what)
        return json.dumps({'message': work}).encode()
    monkeypatch.setattr(crossref, 'fetch', fetch)
    before = page.get('/api/bibtex', id=paper['id'])
    assert before['crossref'] and asked == []                                   # nothing goes there by itself
    after = page.post('/api/crossref', id=paper['id'])
    assert asked == [paper['doi']] and not after['crossref'] and 'Aldermoor, Quentin and Tarn, Zoe' in after['text'] and '{10--20}' in after['text']
    assert page.get('/api/bibtex', id=paper['id'])['text'] == after['text'] and len(asked) == 1
    assert not page.post('/api/crossref', id='0' * 12)['ok'] and not page.post('/api/crossref')['ok'] and page.ask('GET', '/api/crossref').status == 404


@pytest.mark.parametrize('fault, said', [
    (urllib.error.HTTPError('', 404, '', {}, None), 'does not know'), (urllib.error.HTTPError('', 503, '', {}, None), '503'), (urllib.error.URLError('none'), 'online'), (TimeoutError(), 'online'),
    (ValueError(), 'not understood')])
def test_crossref_does_not_answer(page, paper, monkeypatch, fault, said):
    def fetch(_):
        raise fault
    monkeypatch.setattr(crossref, 'fetch', fetch)
    reply = page.post('/api/crossref', id=paper['id'])
    assert not reply['ok'] and said in reply['message'] and page.get('/api/bibtex', id=paper['id'])['crossref'] and page.server.crossref.known(paper['doi']) is None


def test_without_a_doi_there_is_nothing_to_ask(page):
    paper = page.one('zoetrope')['id']
    assert not page.get('/api/bibtex', id=paper)['crossref'] and 'no DOI' in page.post('/api/crossref', id=paper)['message']


def test_only_the_doi_leaves_the_computer(monkeypatch):
    monkeypatch.undo()                          # the real one, without its network
    sent = []

    class Reply(io.BytesIO):
        pass
    monkeypatch.setattr(urllib.request.OpenerDirector, 'open', lambda self, request, timeout: sent.append((request, timeout)) or Reply(b'{}'))
    crossref.fetch('10.1000/made(up)<1>;2')
    (request, timeout), = sent
    assert (request.full_url, request.data, request.get_method(), timeout) == ('https://api.crossref.org/works/10.1000%2Fmade%28up%29%3C1%3E%3B2', None, 'GET', 15)
    assert dict(request.header_items()) == {'User-agent': 'reference-lookup/1', 'Accept': 'application/json'}


# ---- the papers that are not here: tests/test_online.py has the services; here, the addresses

@pytest.fixture
def online(fresh, monkeypatch, tmp_path):
    fresh.post('/api/settings', downloads=str((tmp_path / 'Papers').mkdir() or tmp_path / 'Papers'))
    fresh.read()
    fresh.services = Services(monkeypatch, openalex={'meta': {'count': 2}, 'results': [alex('Gain of a made-up fibre', doi='10.1000/x', pdf='https://free.example.org/a.pdf'), alex('First gain')]})
    fresh.services.files['https://free.example.org/a.pdf'] = FREE
    return fresh


def answered(client, q):
    now = client.post('/api/online', q=q)
    while now.get('busy'):
        now = client.get('/api/online', q=q, seen=now['version'])
    return now


def test_a_paper_found_then_fetched_is_read_with_the_others(online, tmp_path):
    assert online.get('/api/online', q='gain') == online.post('/api/online', q='gain', known=True) == {'ok': True, 'asked': False} and online.services.asked == []
    now = answered(online, 'gain')
    assert now['asked'] and [p['pdf'] for p in now['papers']] == [True, False] and all(p['held'] is None for p in now['papers'])
    paper = now['papers'][0]['id']
    before = online.get('/api/progress')['progress']['ended']
    assert paper in online.post('/api/fetch', id=paper)['fetches']
    while (told := online.get('/api/fetched')['fetches'][paper])['state'] == 'coming':
        time.sleep(0.02)
    assert told['state'] == 'here' and (tmp_path / 'Papers/(2018, Martin, JLT) Gain of a made-up fibre.pdf').is_file()
    online.read(before + 1)
    (d,) = online.get('/api/search', q='zoetrope')['documents']
    assert d['id'] == told['document'] and d['folder'] == str(tmp_path / 'Papers')
    now = online.post('/api/online', q='gain', known=True)
    assert [p['held'] for p in now['papers']] == [d['id'], None] and len(online.services.asked) == 7


def test_a_paper_fetched_then_taken_away_may_be_fetched_again(online, tmp_path):
    paper = answered(online, 'gain')['papers'][0]['id']
    for _ in range(2):
        before = online.get('/api/progress')['progress']['ended']
        online.post('/api/fetch', id=paper)
        while online.get('/api/fetched')['fetches'][paper]['state'] == 'coming':
            time.sleep(0.02)
        online.read(before + 1)
        (now, _) = online.post('/api/online', q='gain', known=True)['papers']
        assert now['held'] and now['fetch']['state'] == 'here'
        pathlib.Path(now['fetch']['path']).unlink()
        small.tinypdf.write(tmp_path / 'Papers/kept.pdf', ['Something else'])
        online.post('/api/update')
        online.read(before + 2)
        (now, _) = online.post('/api/online', q='gain', known=True)['papers']
        assert now['held'] is None and now['fetch'] is None and now['pdf']


def test_only_the_services_chosen_are_asked(online):
    names = [s['id'] for s in online.get('/api/settings')['services']]
    ended = online.get('/api/progress')['progress']['ended']
    r = online.post('/api/settings', not_asked=[n for n in names if n != 'openalex'] + ['nobody'])
    assert [s['id'] for s in r['services'] if s['on']] == ['openalex'] and online.get('/api/progress')['progress']['ended'] == ended, 'nothing to read again'
    answered(online, 'gain')
    assert online.services.hosts() == {'api.openalex.org'}
    online.post('/api/settings', not_asked=names)
    assert not online.post('/api/online', q='gain')['ok']


def test_a_page_opens_in_the_computer_s_browser(online, monkeypatch):
    opened_there = []
    monkeypatch.setattr(server.documents, 'browse', opened_there.append)
    with_doi, without = (p['id'] for p in answered(online, 'gain')['papers'])
    assert online.post('/api/online/open', id=with_doi)['ok'] and online.post('/api/online/open', site='scholar', q='gain & <loss>')['ok']
    assert opened_there == ['https://doi.org/10.1000/x', 'https://scholar.google.com/scholar?q=gain%20%26%20%3Closs%3E']
    for wrong in ({'id': without}, {'id': 'x'}, {}, {'site': 'file:///', 'q': 'x'}, {'site': 'scholar'}):
        assert not online.post('/api/online/open', **wrong)['ok'], wrong
    assert len(opened_there) == 2


def test_the_reference_of_a_paper_that_is_not_here(online, monkeypatch):
    asked = []
    monkeypatch.setattr(crossref, 'fetch', lambda doi: asked.append(doi) or json.dumps({'message': {'type': 'journal-article', 'title': ['Gain of a made-up fibre'], 'container-title': ['Optics Express'],
                        'volume': '3', 'page': '1-2', 'issued': {'date-parts': [[2018]]}, 'author': [{'given': 'Anne', 'family': 'Martin'}]}}).encode())
    with_doi, without = (p['id'] for p in answered(online, 'gain')['papers'])
    r = online.post('/api/online/bibtex', id=with_doi)
    assert 'Opt. Express' in r['text'] and '{1--2}' in r['text'] and asked == ['10.1000/x']
    assert 'First gain' in online.post('/api/online/bibtex', id=without)['text'] and online.post('/api/online/bibtex', id=with_doi)['text'] == r['text'] and len(asked) == 1

    def no(_):
        raise TimeoutError
    monkeypatch.setattr(crossref, 'fetch', no)
    online.server.crossref.place = online.server.crossref.place / 'elsewhere'
    assert 'Gain of a made-up fibre' in online.post('/api/online/bibtex', id=with_doi)['text'], 'without Crossref, what the list says'


def test_a_folder_of_the_downloads_that_is_gone(online, tmp_path):
    paper = answered(online, 'gain')['papers'][0]['id']
    (tmp_path / 'Papers').rmdir()
    assert 'is not there' in online.post('/api/fetch', id=paper)['message'] and not (tmp_path / 'Papers').exists()


def test_odd_questions(online, capsys):
    for wrong in ({}, {'q': 3}, {'q': ''}, {'q': '-gain'}):
        assert not online.post('/api/online', **wrong)['ok'], wrong
    assert not online.get('/api/online', q='gain', seen='x')['ok'] and online.post('/api/fetch/stop')['ok'] and not online.post('/api/fetch')['ok']
    assert online.services.asked == [] and capsys.readouterr().err == ''


# ---- the name of the library given to a file ----------------------------------------------------------------------------------------

PAPER = {'title': 'Quiet lines for slow rivers', 'subject': '2023 Conference;10.1109/OECC00000.2023.10000001'}
NAMED = '(2023, Oldenbrook, OECC) Quiet lines for slow rivers.pdf'


def unnamed(fresh, name='B___Two/download.pdf', lines=('Quiet lines for slow rivers', 'Mira Oldenbrook'), **more):
    """A paper that has not its name, read by the index."""
    path = small.tinypdf.write(fresh.server.index.library / name, ['\n'.join(lines)], **{**PAPER, **more})
    fresh.server.update()
    fresh.settled()
    return path


def names(fresh, **given):
    for _ in range(500):
        told = fresh.get('/api/names', **given)
        if not told['left']:
            return told
        time.sleep(0.02)
    raise AssertionError(told)


def test_a_file_takes_its_name_and_its_former_one_again(fresh):
    was = unnamed(fresh)
    content, date = was.read_bytes(), was.stat().st_mtime_ns
    told = names(fresh)
    (file,) = told['files']
    assert (file['place'], file['proposal']['name'], file['proposal']['state'], told['counts']) == ('B___Two/download.pdf', NAMED, 'sure', {'sure': 1, 'check': 0}), 'those that have their name are not told'
    assert names(fresh, q='rivers')['files'] and names(fresh, q='title:rivers')['files'] and not names(fresh, q='volcano')['files'] and not names(fresh, state='check')['files']
    one = {'id': file['id'], 'place': file['place'], **{k: file['proposal'][k] for k in ('year', 'author', 'venue', 'title')}}
    assert fresh.post('/api/rename', files=[one], look=True) == {'ok': True, 'name': NAMED} and was.exists()
    done = fresh.post('/api/rename', files=[one])
    now = was.with_name(NAMED)
    assert (done['done'], done['name'], done['refused']) == (1, NAMED, []) and not was.exists() and now.read_bytes() == content and now.stat().st_mtime_ns == date
    assert not names(fresh)['files'], 'before the index knows'
    fresh.settled()
    assert fresh.get('/api/document', id=file['id'])['document']['places'] == [f'B___Two/{NAMED}'], 'the same document, read no second time'
    assert fresh.post('/api/unname', undo=done['undo']) == {'ok': True} and was.read_bytes() == content and not now.exists()
    assert not fresh.post('/api/unname', undo=done['undo'])['ok']
    log = [json.loads(line) for line in (fresh.server.private / 'renamed.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [(pathlib.Path(r['was']).name, pathlib.Path(r['now']).name) for r in log] == [('download.pdf', NAMED), (NAMED, 'download.pdf')]


def test_what_cannot_be_renamed_stays_and_says_why(fresh):
    was = unnamed(fresh)
    ident = names(fresh)['files'][0]['id']
    whole = {'id': ident, 'place': 'B___Two/download.pdf', 'year': '2023', 'author': 'Oldenbrook', 'venue': 'OECC', 'title': 'Quiet lines for slow rivers'}

    def refused(why, **change):
        told = fresh.post('/api/rename', files=[{**whole, **change}])
        assert not told['ok'] and why in told['message'] and was.exists(), told
    refused('title is needed', title=' ')
    refused('four figures', year='23')
    refused('no longer in its place', place='B___One/download.pdf')
    refused('Which file?', id='../../etc')
    refused('Which name?', author=['x'])
    was.with_name(NAMED).write_bytes(b'mine')
    refused('has this name')
    assert was.with_name(NAMED).read_bytes() == b'mine'
    was.with_name(NAMED).unlink()
    was.write_bytes(was.read_bytes() + b'% more')
    refused('has changed')
    out = fresh.post('/api/rename', files=[{**whole, 'title': '../../outside'}], look=True)
    assert out['name'] == '(2023, Oldenbrook, OECC) ..-..-outside.pdf', 'never out of its folder'
    assert not fresh.post('/api/rename', files=[])['ok'] and not fresh.post('/api/rename')['ok']
    assert not (fresh.server.private / 'renamed.jsonl').exists()


def test_several_at_once_one_refused(fresh):
    first, second = unnamed(fresh), unnamed(fresh, 'B___Two/another.pdf', ('Loud lines for slow rivers', 'Ann Bly'), title='Loud lines for slow rivers')
    files = [{'id': f['id'], 'place': f['place'], **{k: f['proposal'][k] for k in ('year', 'author', 'venue', 'title')}} for f in names(fresh)['files']]
    assert len(files) == 2
    files.append({**files[0], 'place': 'B___Two/gone.pdf'})
    done = fresh.post('/api/rename', files=files)
    assert done['done'] == 2 and [r['place'] for r in done['refused']] == ['B___Two/gone.pdf'] and not first.exists() and not second.exists()
    assert fresh.post('/api/unname', undo=done['undo'])['ok'] and first.exists() and second.exists()


def test_a_former_name_taken_meanwhile_is_not_written_over(fresh):
    was = unnamed(fresh)
    f = names(fresh)['files'][0]
    done = fresh.post('/api/rename', files=[{'id': f['id'], 'place': f['place'], **{k: f['proposal'][k] for k in ('year', 'author', 'venue', 'title')}}])
    was.write_bytes(b'mine')
    told = fresh.post('/api/unname', undo=done['undo'])
    assert not told['ok'] and 'former name' in told['message'] and was.read_bytes() == b'mine' and was.with_name(NAMED).exists()


def test_names_that_others_hold_are_left_aside(fresh):
    unnamed(fresh, 'B___Two/Report/figures/curve.pdf', ('A curve',), title=None, subject=None)
    unnamed(fresh, 'B___Two/(Bexfield, 2004) A treatise/chapter 2.pdf', ('A chapter',), title=None, subject=None)
    assert [f['place'] for f in names(fresh)['files']] == ['B___Two/Report/figures/curve.pdf']
    (fresh.server.index.library / 'B___Two/Report/report.tex').write_text('calls figures/curve.pdf')
    assert names(fresh)['files'] == []


def test_the_name_of_any_document(fresh):
    was = unnamed(fresh)
    ident = names(fresh)['files'][0]['id']
    told = fresh.get('/api/name', id=ident, place='B___Two/download.pdf')
    assert (told['file'], told['proposal']['name']) == ('download.pdf', NAMED) and was.exists()
    assert not fresh.get('/api/name', id=ident, place='B___Two/elsewhere.pdf')['ok']
