"""The scans read by another program, here a played one (played_reader.py): its text in the index, kept for good, and what is refused. By the engine, by the server, from a terminal."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from interface import scanning
from interface.server import Server
from library import pdf, scans
from library.index import Index
import tinypdf

ROOT = Path(__file__).resolve().parents[1]
SCAN, PAPER = 'Top_A/X_Courses/(1987, Carrow, PTL) Lectures on series.pdf', 'Top_A/X_Articles/(2018, Zhang, ACP) Light in a fibre.pdf'


def reader(play):
    return f'{sys.executable} -B {ROOT}/tests/played_reader.py {play}'


@pytest.fixture
def made(tmp_path):
    library = tmp_path / 'library'
    tinypdf.write(library / SCAN, [None, None, None], title='The zither resonates')
    tinypdf.write(library / PAPER, ['Polarisation of light in a long fibre.'])
    index = Index(tmp_path / 'private', library)
    index.update()
    return index


def scan(index):
    (d,) = index.search('', state='no_text').documents
    return d


def read(index, play='quick'):
    d = scan(index)
    return d['id'], scanning.read(index.place, reader(play).split(), index.file(d['id']), d['id'], d['pages'])


def test_a_scan_that_is_read_is_found_by_its_words_page_by_page(made):
    before = {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in made.library.rglob('*')}
    assert made.search('zither').total == made.search('converges').total == 0
    ident, _ = read(made)
    report = made.update()
    (d,) = made.search('converges').documents
    assert (d['id'], d['state'], d['reason'], d['found'], d['pages']) == (ident, 'ok', 'scan', [1, 2, 3], 3) and report.no_text == 0
    assert made.search('"sheet 2"').documents[0]['found'] == [2] and made.overview()['no_text'] == 0
    assert {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in made.library.rglob('*')} == before, 'the library is only read'
    assert made.search('Lectures').documents[0]['id'] == ident, 'its name still finds it'
    assert made.search('title:zither').documents[0]['id'] == ident and made.document(ident)['own_title'] == 'The zither resonates', 'the title of its data, which its pages now say'


def test_nothing_but_words_is_taken_from_a_picture(made):
    ident, _ = read(made)
    made.update()
    d = made.document(ident)
    assert d['doi'] is None and d['own_year'] is None and d['year'] == 1987
    assert 'misread' not in made.bibtex(ident) and made.called('10.1000/misread.0') is None


def test_it_is_never_to_be_read_again(made):
    ident, _ = read(made)
    made.update()
    made.close()
    for file in made.place.glob('index.*'):
        file.unlink()
    made.update()                                           # the index made again from nothing
    assert made.search('converges').documents[0]['id'] == ident
    report = made.update()
    assert (report.added, report.changed, report.no_text) == (0, 0, 0)


def test_the_document_leaves_with_its_words(made):
    read(made)
    made.update()
    (made.library / SCAN).unlink()
    made.update()
    assert made.search('converges').total == 0 and made.overview()['documents'] == 1


@pytest.mark.parametrize('play, why', [('refuses', 'the board went silent'), ('breaks', 'failed'), ('blank', 'hardly a word'), ('short', 'hardly a word')])
def test_what_is_not_read_is_said_and_nothing_is_kept(made, play, why):
    with pytest.raises(scans.Unread, match=why):
        read(made, play)
    assert not (made.place / 'scans').exists() or not any((made.place / 'scans').iterdir())
    made.update()
    assert scan(made)['state'] == 'no_text'


def test_a_file_that_changed_is_not_filed_under_the_former_one(made):
    d = scan(made)
    tinypdf.write(made.library / SCAN, [None, None, None, None])
    with pytest.raises(scans.Unread, match='has changed'):
        scanning.read(made.place, reader('quick').split(), made.file(d['id']), d['id'], d['pages'])


def test_a_text_that_is_not_of_these_pages_changes_nothing(made):
    d = scan(made)
    sha = scanning._sha(made.file(d['id']))
    for text in ('', 'one page of words only, though three are wanted in this scan', '\f\f\f'):
        scans.keep(made.place, sha, text)
        made.update()
        assert scan(made)['id'] == d['id']


def test_the_program_that_reads(monkeypatch):
    monkeypatch.delenv('BIB_READER', raising=False)
    assert scans.command([]) == [] and scans.command(['a', 'b c']) == ['a', 'b c'] and scans.command(['a'], {'BIB_READER': 'x "y z"'}) == ['x', 'y z']
    assert scans.look([]) is None and scans.look(['/nowhere/reader']) is None and scans.look(reader('nobody').split()) is None and scans.look(['true']) is None
    assert scans.look(reader('quick').split()) == {'name': 'the made-up reader', 'ready': True, 'why': '', 'page_s': 30}
    for words, why in (([], 'no program'), (['/nowhere/reader'], 'does not start')):
        with pytest.raises(scans.Unread, match=why):
            scans.read(words, 'x.pdf')


# ---- the server -------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def served(made, monkeypatch, tmp_path):
    def start(play):
        monkeypatch.setenv('BIB_READER', reader(play)) if play else monkeypatch.delenv('BIB_READER', raising=False)
        running.append(Server(0, private=made.place, library=made.library, ticket_store=tmp_path / 'tickets'))
        return running[-1]
    running = []
    yield start
    for server in running:
        server.server_close()


def until(server, ident, *states):
    end = time.monotonic() + 20
    while time.monotonic() < end:
        now = server.scans.told().get(ident)
        if now and now['state'] in states:
            return now
        time.sleep(0.02)
    raise AssertionError((states, server.scans.told()))


def test_the_server_reads_a_scan_when_asked(made, served):
    server, ident = served('quick'), scan(made)['id']
    assert server.scanned({'look': '1'}) == {'scans': {}, 'reader': {'name': 'the made-up reader', 'ready': True, 'why': '', 'page_s': 30}}
    assert ident in server.scan({'id': ident})['scans']
    until(server, ident, 'done')
    assert server.scanned({}) == {'scans': {}}, 'told once'
    assert server.document({'id': ident, 'q': 'converges'})['document']['found'] == [1, 2, 3]
    with pytest.raises(scanning.Refused, match='has its text'):
        server.scan({'id': ident})


def test_the_server_stops_a_scan_and_says_a_failure(made, served):
    server, ident = served('slow'), scan(made)['id']
    server.scan({'id': ident})
    until(server, ident, 'waits', 'works')
    process = server.scans.process
    assert server.stop_scan({'id': ident}) == {'scans': {}}
    assert process.wait(10) == 143
    server.scan({'id': ident})
    until(server, ident, 'done')
    server = served('refuses')
    assert made.search('converges').total == 1


def test_a_failure_is_said_and_may_be_tried_again(made, served, monkeypatch):
    server, ident = served('refuses'), scan(made)['id']
    server.scan({'id': ident})
    assert until(server, ident, 'failed')['why'] == 'the board went silent'
    monkeypatch.setenv('BIB_READER', reader('quick'))
    server.scan({'id': ident})
    until(server, ident, 'done')


def test_without_a_program_nothing_is_offered(made, served):
    server, ident = served(None), scan(made)['id']
    assert server.scanned({'look': '1'})['reader'] is None
    for given, why in (({'id': ident}, 'No program'), ({'id': 'f' * 12}, 'no longer in its place'), ({'id': '../x'}, 'no longer in the index')):
        with pytest.raises(Exception, match=why):
            server.scan(given)


def test_closing_the_window_stops_what_is_read(made, served):
    server, ident = served('slow'), scan(made)['id']
    server.scan({'id': ident})
    until(server, ident, 'waits', 'works')
    process, begun = server.scans.process, time.monotonic()
    server.scans.close(20)
    assert process.poll() is not None and time.monotonic() - begun < 5 and not server.scans.thread.is_alive()


# ---- from a terminal --------------------------------------------------------------------------------------------------------------

def test_from_a_terminal(made):
    def run(*words, **more):
        env = {k: v for k, v in os.environ.items() if k != 'BIB_READER'}
        return subprocess.run(['sh', str(ROOT / 'literature-search.sh'), *words], env={**env, 'BIB_PRIVATE': str(made.place), 'BIB_LIBRARY': str(made.library), 'BIB_PYTHON': sys.executable, **more}, capture_output=True, text=True, timeout=60)
    ident = scan(made)['id']
    r = run('read', ident)
    assert r.returncode == 1 and 'no program reads the scans' in r.stderr
    assert json.loads(run('reader').stdout) == {'command': [], 'reader': None}
    assert json.loads(run('reader', *reader('quick').split()).stdout)['reader']['name'] == 'the made-up reader'
    assert json.loads((made.place / 'settings.json').read_text())['reader'] == reader('quick').split()
    r = run('read', ident)
    assert r.returncode == 0 and f'{ident}  read' in r.stdout and made.search('converges').total == 1
    r = run('read', ident)
    assert r.returncode == 1 and 'has its text' in r.stderr
    assert pdf.SCAN == made.document(ident)['reason']
