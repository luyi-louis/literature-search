"""The papers to download later: the list and its files, the PDFs that the browser brought, the addresses of the server, the terminal. Every paper is made up; no test leaves the computer."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

import services
import tinypdf
from interface import crossref, documents, places, wanting
from library import wanted as wants
from library.wanted import Unwanted, Wanted
from test_server import Client, closed, opened

ROOT = Path(__file__).resolve().parents[1]
OLD = 'key\tdoi\tlink\twhy it is not here\thow\torder\tstate\tsince\n'            # the list of a project, as it was written before this one
TABLE = OLD + '\n'.join(('low1950\t10.1000/low.50\thttps://doi.org/10.1000/low.50\tclosed\taccounts\tthen\twanted\t2026-11-02',
                         'tarn1960\t10.1000/Tarn.60\thttps://doi.org/10.1000/Tarn.60\tfree, refused to a program\tby hand\tfirst\twanted\t2026-11-02',
                         'book1959\t\tISBN 978-0-00-000000-2\tclosed\tshop\tfirst\twanted\t2026-11-02'))
BIB = '''@article{low1950, author = {Low, D. and M{\\"u}ller, A.}, title = {Heat in a {LONG} made-up cylinder}, journal = {J. Made-up Heat}, year = {1950}, doi = {10.1000/low.50}}
@book{book1959, author = {Kestrel, Anne}, title = {Conduction in made-up solids}, publisher = {Nowhere Press}, year = {1959}}
@article{other, title = {Nobody wants this one here}, year = {1999}}'''


# ---------------------------------------------------------------- the files

def test_a_list_with_its_references_beside_it(tmp_path):
    kept = Wanted(tmp_path)
    told = kept.add(wants.joined(wants.read(TABLE), wants.read(BIB)), project='splices')
    assert len(told['added']) == 3 and not told['known'] and not told['unread']
    tarn, book, low = kept.papers()
    assert (tarn['doi'], tarn['why'], tarn['first'], tarn['title']) == ('10.1000/tarn.60', 'refused', True, '')
    assert (book['title'], book['kind'], book['why'], book['said'], book['link']) == ('Conduction in made-up solids', 'book', 'closed', 'ISBN 978-0-00-000000-2', '')
    assert (low['title'], low['authors'], low['venue'], low['year'], low['first'], low['since'], low['projects']) == ('Heat in a LONG made-up cylinder', 'Low, D.; Müller, A.', 'J. Made-up Heat', 1950, False, '2026-11-02', ['splices'])
    assert [wants.address(p) for p in (tarn, book)] == ['https://doi.org/10.1000/tarn.60', '']


@pytest.mark.parametrize('form', ['tsv', 'bib'])
def test_what_is_written_is_read_again(tmp_path, form):
    one, two = Wanted(tmp_path / 'one'), Wanted(tmp_path / 'two')
    one.add(wants.joined(wants.read(TABLE), wants.read(BIB)), project='splices')
    two.add(wants.read({'tsv': wants.write_table, 'bib': wants.write_bib}[form](one.papers())))
    kept = ('doi', 'title', 'authors', 'year', 'venue', 'kind') if form == 'bib' else [k for k in one.papers()[0] if k != 'id']
    papers = [[{k: p[k] for k in kept} for p in sorted(w.papers(), key=lambda p: p['key'])] for w in (one, two)]
    if form == 'bib':                                               # a paper of which only the DOI is known has an entry all the same
        papers = [[p for p in some if p['title']] for some in papers]
    assert papers[0] == papers[1] and len(papers[0]) > 1


@pytest.mark.parametrize('text, found', [
    ('10.1000/a.1', ['10.1000/a.1']), ('https://doi.org/10.1000/A.1\n doi:10.1000/b(2)3, and (10.1000/c.3).', ['10.1000/a.1', '10.1000/b(2)3', '10.1000/c.3']),
    ('https://papers.example.org/one.html', ['https://papers.example.org/one.html']), ('nothing here\nnor here', []), ('', []), ('file:///etc/passwd\njavascript:alert(1)', [])])
def test_what_is_pasted(tmp_path, text, found):
    kept = Wanted(tmp_path)
    kept.add(wants.read(text))
    assert [p['doi'] or p['link'] for p in kept.papers()] == found


@pytest.mark.parametrize('said, why', [('closed', 'closed'), ('an account is needed', 'closed'), ('refused to a program', 'refused'), ('a page, not a PDF', 'refused'), ('free, no PDF given to a program', 'refused'),
                                       ('too long', 'silent'), ('could not be reached', 'silent'), ('free, no answer in time (NASA)', 'silent'), ('', ''), ('who knows', '')])
def test_why_it_is_not_here(said, why):
    assert wants.why_failed(said)[0] == why


# ---------------------------------------------------------------- the list

def test_one_paper_is_there_once_and_takes_what_was_missing(tmp_path):
    kept = Wanted(tmp_path)
    ident, = kept.add([{'doi': '10.1000/a.1'}], project='one')['added']
    told = kept.add([{'link': 'https://doi.org/10.1000/A.1', 'title': 'A made-up title of some length', 'why': 'closed', 'order': 'first'}], project='two')
    assert told == {'added': [], 'known': [ident], 'unread': 0}
    p, = kept.papers()
    assert (p['title'], p['why'], p['first'], p['projects']) == ('A made-up title of some length', 'closed', True, ['one', 'two'])
    kept.add([{'doi': '10.1000/a.1', 'title': 'Another title that comes too late', 'why': 'silent'}])
    assert kept.papers() == [p], 'what is known is not written over'
    assert kept.find(title='A MADE-UP title of some length', year=None)['id'] == ident
    assert kept.find(doi='10.1000/zzz', title='A made-up title of some length') is None, 'another DOI is another paper'
    assert kept.find(doi='https://doi.org/10.1000/a.1')['id'] == ident


def test_changed_taken_off_and_put_back(tmp_path):
    kept = Wanted(tmp_path)
    a, b, c = kept.add([{'doi': f'10.1000/{n}'} for n in 'abc'])['added']
    kept.change(c, first=True)
    assert [p['id'] for p in kept.papers()] == [c, a, b]
    gone = kept.drop([a])
    assert [p['id'] for p in kept.papers()] == [c, b]
    kept.back(gone)
    kept.back(gone)
    assert [p['id'] for p in kept.papers()] == [c, a, b]
    kept.change(a, got=True)
    assert [p['got'] for p in kept.papers()] == [False, True, False]
    with pytest.raises(Unwanted):
        kept.change('0' * 12, got=True)


def test_two_programs_write_in_it(tmp_path):
    window, terminal = Wanted(tmp_path), Wanted(tmp_path)
    window.add([{'doi': '10.1000/a'}])
    terminal.add([{'doi': '10.1000/b'}])
    window.add([{'doi': '10.1000/c'}])
    assert len(terminal.papers()) == len(window.papers()) == 3


@pytest.mark.parametrize('broken', [b'{', b'[]', b'{"schema": "other"}', b'\xff\xfe', b'{"schema": "literature-search/wanted/1", "papers": 3}'])
def test_a_list_that_cannot_be_read_is_set_aside(tmp_path, broken):
    (tmp_path / 'wanted.json').write_bytes(broken)
    kept = Wanted(tmp_path)
    assert kept.papers() == [] and 'set aside' in kept.note
    kept.add([{'doi': '10.1000/a'}])
    aside, = tmp_path.glob('wanted.broken-*.json')
    assert aside.read_bytes() == broken and len(Wanted(tmp_path).papers()) == 1


def test_no_list_writes_nothing(tmp_path):
    kept = Wanted(tmp_path / 'none')
    assert kept.papers() == [] and kept.drop(['x']) == [] and not (tmp_path / 'none').exists()


# ---------------------------------------------------------------- what the browser brought

@pytest.fixture
def desk(tmp_path):
    here = {}
    (tmp_path / 'Downloads').mkdir()
    made = wanting.Wanting(tmp_path / 'private', lambda doi, title, year: here.get(doi), lambda: tmp_path / 'Downloads', lambda: tmp_path / 'Papers')
    made.list.add([{'doi': '10.1000/a.1', 'title': 'Heat in a made-up cylinder', 'authors': 'Low, D.; Tarn, C.', 'year': '1950', 'venue': 'Applied Optics'}, {'title': 'Conduction in the solids that nobody made', 'year': 1959}])
    made.here, made.place = here, tmp_path
    return made


def brought(desk, name, pages, seconds=-5, **more):
    path = tinypdf.write(desk.place / 'Downloads' / name, pages, **more)
    os.utime(path, (time.time() + seconds,) * 2)
    return path


def ready(desk, monkeypatch):
    monkeypatch.setattr(wanting, 'SETTLED', 0)
    return desk.take()


def test_a_pdf_is_known_by_its_doi_or_its_title(desk, monkeypatch):
    one = brought(desk, '1-s2.0-main.pdf', ['A title cut\ndoi: 10.1000/A.1\nWords.', 'End.'])
    brought(desk, 'scan0001.pdf', ['CONDUCTION IN THE SOLIDS\nthat nobody made\nA. Kestrel', 'End.'])
    brought(desk, 'invoice.pdf', ['An invoice of the shop', 'Total: 12'])
    brought(desk, 'cites.pdf', ['Another paper\ndoi: 10.1000/z.9\nIt speaks of Conduction in the solids that nobody made', 'End.'])
    names = sorted(name for _, name in ready(desk, monkeypatch))
    assert names == ['(1950, Low, AO) Heat in a made-up cylinder.pdf', '(1959, s.a., s.i.) Conduction in the solids that nobody made.pdf']
    assert sorted(p.name for p in (desk.place / 'Papers').iterdir()) == names and one.is_file(), 'the file of the browser stays'
    assert (desk.place / 'Papers' / names[0]).read_bytes() == one.read_bytes() and not os.path.samefile(desk.place / 'Papers' / names[0], one)
    assert desk.take() == [], 'not twice while the index is being read'


def test_what_is_older_than_the_list_is_not_opened(desk, monkeypatch):
    path = brought(desk, 'old.pdf', ['Old\ndoi: 10.1000/a.1\nWords.'])
    monkeypatch.setattr(wanting, 'SETTLED', 0)
    opened_ = []
    monkeypatch.setattr(wanting.pdf, 'read', lambda *a: opened_.append(a))
    real = os.scandir

    class Old:
        def __init__(self, entry):
            self.name, self.path, self._entry = entry.name, entry.path, entry

        def is_file(self, **more):
            return self._entry.is_file(**more)

        def stat(self, **more):
            state = self._entry.stat(**more)
            return type('S', (), {'st_mtime': 1e9, 'st_ctime': 1e9, 'st_size': state.st_size, 'st_mtime_ns': state.st_mtime_ns})

    class Folder:
        def __init__(self, place):
            self.entries = [Old(e) for e in real(place)]

        def __enter__(self):
            return iter(self.entries)

        def __exit__(self, *_):
            pass
    monkeypatch.setattr(wanting.os, 'scandir', Folder)
    assert desk.take() == [] and opened_ == [] and path.is_file()


def test_a_file_still_being_written_waits(desk):
    brought(desk, 'now.pdf', ['x\ndoi: 10.1000/a.1\n'], seconds=0)
    assert desk.take() == []


def test_nothing_is_opened_when_nothing_is_wanted(desk, monkeypatch):
    brought(desk, 'a.pdf', ['x\ndoi: 10.1000/a.1\n'])
    monkeypatch.setattr(wanting.pdf, 'read', lambda *a: pytest.fail('opened'))
    for p in desk.list.papers():
        desk.list.change(p['id'], got=True)
    assert ready(desk, monkeypatch) == []


# ---------------------------------------------------------------- the server

@pytest.fixture
def running(tmp_path, monkeypatch):
    monkeypatch.setenv('BIB_DOWNLOADS', str(tmp_path / 'Downloads/Papers'))
    (tmp_path / 'Downloads').mkdir()
    tinypdf.write(tmp_path / 'library/B___One/(1950, Low, AO) Heat in a made-up cylinder that is here.pdf', ['Heat in a made-up cylinder that is here\ndoi: 10.1000/here.1'])
    server = opened(tmp_path, tmp_path / 'library')
    server.update()
    client = Client(server)
    client.read()
    yield client
    closed(server)


def test_the_list_on_the_server(running, monkeypatch):
    assert running.get('/api/start')['wanted'] == 0 and running.get('/api/wanted')['papers'] == []
    r = running.post('/api/wanted', text='10.1000/here.1\n10.1000/away.1', project='splices')
    here, away = r['papers']
    assert here['here'] and not away['here'] and r['left'] == 1 == running.get('/api/start')['wanted']
    assert running.post('/api/wanted', text='no number')['message'] == 'No DOI and no link there'
    seen = []
    monkeypatch.setattr(documents, 'browse', seen.append)
    r = running.post('/api/wanted/open', id=away['id'])
    assert seen == ['https://doi.org/10.1000/away.1'] and r['papers'][1]['opened']
    monkeypatch.setattr(crossref, 'fetch', lambda doi: json.dumps({'message': services.crossref('Heat that is away', doi, year=1951, family='Tarn')}).encode())
    p = running.post('/api/wanted/complete', id=away['id'])['papers'][1]
    assert (p['title'], p['authors'], p['year'], p['kind']) == ('Heat that is away', 'Tarn, Anne B.', 1951, 'article')
    running.post('/api/wanted/open', id=away['id'], site='scholar')
    assert seen[-1] == 'https://scholar.google.com/scholar?q=Heat%20that%20is%20away'
    assert running.post('/api/wanted/change', id=away['id'], got=True)['left'] == 0
    r = running.post('/api/wanted/drop', ids=[away['id']])
    assert r['gone'] == 1 and len(r['papers']) == 1
    assert len(running.post('/api/wanted/back', undo=r['undo'])['papers']) == 2 and not running.post('/api/wanted/back', undo=r['undo'])['ok']
    assert running.get('/api/wanted/file', form='tsv')['text'].splitlines()[2].startswith('\t10.1000/away.1\thttps://doi.org/10.1000/away.1\tHeat that is away') and '@article{' in running.get('/api/wanted/file', form='bib')['text']


@pytest.mark.parametrize('path, given', [('/api/wanted', {}), ('/api/wanted', {'text': 3}), ('/api/wanted', {'text': '10.1000/a', 'project': 3}), ('/api/wanted', {'id': 'no'}), ('/api/wanted/change', {'id': 'no', 'got': True}),
                                         ('/api/wanted/change', {'id': 'no'}), ('/api/wanted/drop', {'ids': 'no'}), ('/api/wanted/back', {}), ('/api/wanted/open', {}), ('/api/wanted/complete', {})])
def test_what_is_not_understood_is_refused_in_a_sentence(running, path, given, capsys):
    r = running.post(path, **given)
    assert r['ok'] is False and 'error of the program' not in r['message'] and capsys.readouterr().err == ''


def test_a_paper_brought_by_the_browser_comes_into_the_library(running, tmp_path, monkeypatch):
    monkeypatch.setattr(wanting, 'SETTLED', 0)
    running.post('/api/wanted', text='10.1000/away.1')
    tinypdf.write(tmp_path / 'Downloads/x.pdf', ['A paper that was away\ndoi: 10.1000/away.1\nIt speaks of a zoetrope.'])
    running.post('/api/wanted/look')
    limit = time.monotonic() + 20
    while running.get('/api/wanted')['left'] and time.monotonic() < limit:
        time.sleep(0.05)
    told = running.get('/api/wanted')
    assert told['left'] == 0 and [t['name'] for t in told['taken']] == ['(s.d., s.a., s.i.) x.pdf'] and running.one('zoetrope')['id'] == told['papers'][0]['here']


def test_from_the_list_online(running, monkeypatch):
    services.Services(monkeypatch, openalex={'meta': {'count': 2}, 'results': [services.alex('A closed paper on gain', doi='10.1000/shut.1'), services.alex('A free paper on gain', doi='10.1000/free.1', pdf='https://free.example.org/1.pdf')]})
    running.post('/api/online', q='gain')
    limit = time.monotonic() + 10
    while (told := running.get('/api/online', q='gain'))['busy'] and time.monotonic() < limit:
        time.sleep(0.05)
    shut, free = sorted(told['papers'], key=lambda p: p['title'])
    assert shut['wanted'] is None
    running.post('/api/fetch', id=free['id'])
    while running.get('/api/fetched')['fetches'][free['id']]['state'] == 'coming':
        time.sleep(0.02)
    papers = [running.post('/api/wanted', id=p['id'])['papers'][-1] for p in (shut, free)]
    assert [(p['why'], p['said']) for p in papers] == [('closed', ''), ('refused', 'a page, not a PDF')] and papers[0]['authors'] == 'Anne B. Martin; Paul Durand'
    assert all(p['wanted'] for p in running.get('/api/online', q='gain')['papers'])


# ---------------------------------------------------------------- the terminal

def test_the_terminal(tmp_path):
    (tmp_path / 'library').mkdir()
    (tmp_path / 'list.tsv').write_text(TABLE, 'utf-8')
    (tmp_path / 'list.bib').write_text(BIB, 'utf-8')
    env = {**os.environ, 'BIB_PRIVATE': str(tmp_path / 'private'), 'BIB_LIBRARY': str(tmp_path / 'library'), 'BIB_PYTHON': sys.executable}

    def ask(*words):
        return subprocess.run(['sh', str(ROOT / 'literature-search.sh'), 'wanted', *words], env=env, capture_output=True, text=True, timeout=30)
    assert ask('add', str(tmp_path / 'list.tsv'), str(tmp_path / 'list.bib'), '10.1000/more', '--project', 'splices').stdout == '4 added, 0 in the list before\n'
    out = ask().stdout
    assert out.startswith('4 to download, 0 here') and out.index('* Conduction in made-up solids') < out.index('Heat in a LONG made-up cylinder')
    assert ask('got', 'low1950').returncode == ask('drop', '10.1000/more').returncode == 0
    assert [p['key'] for p in json.loads(ask('--json', '--project', 'splices').stdout) if not p['got']] == ['tarn1960', 'book1959']
    assert ask('export', str(tmp_path / 'out.tsv')).returncode == 0 and len((tmp_path / 'out.tsv').read_text().splitlines()) == 4
    for wrong in (('export', str(tmp_path / 'out.tsv')), ('drop', 'nobody'), ('add', 'nothing'), ('add', str(tmp_path / 'none.tsv'))):
        r = ask(*wrong)
        assert r.returncode == 1 and r.stderr and 'Traceback' not in r.stderr, wrong
