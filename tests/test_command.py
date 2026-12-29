"""The library asked by another program: ./literature-search.sh search | duplicates | bibtex | open | file | show, with the window closed. On a small library made here."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from library.index import Index
import tinypdf

ROOT = Path(__file__).resolve().parents[1]
ARTICLE = 'Top_A/X_Articles/(2018, Aldermoor, JLT) Dispersion of hollow fibres.pdf'


@pytest.fixture(scope='module')
def ask(tmp_path_factory):
    place = tmp_path_factory.mktemp('command')
    tinypdf.write(place / 'library' / ARTICLE, ['Dispersion of hollow fibres\ndoi: 10.1000/made.up.1\nWe measure a zoetrope.', 'Nothing here.', 'The zoetrope again.'])
    tinypdf.write(place / 'library' / 'Top_B/lesson.pdf', ['A lesson on lanterns.'])
    Index(place / 'private', place / 'library').update()
    env = {**os.environ, 'BIB_PRIVATE': str(place / 'private'), 'BIB_LIBRARY': str(place / 'library')}

    def run(*words, through=('sh', str(ROOT / 'literature-search.sh')), **more):
        return subprocess.run([*through, *words], env={**env, 'BIB_PYTHON': sys.executable, **more}, capture_output=True, text=True, timeout=30)
    run.place = place
    return run


def test_a_search_in_json_gives_the_pages(ask):
    r = ask('search', 'zoetrope', '--json')
    (d,) = json.loads(r.stdout)['documents']
    assert r.returncode == 0 and d['found'] == [1, 3] and d['path'] == ARTICLE
    assert ask('search', 'zoetrope').stdout.rstrip().endswith('p. 1, 3')
    assert json.loads(ask('search', 'fibres', '--kind', 'book', '--json').stdout)['total'] == 0


@pytest.mark.parametrize('which', ['10.1000/made.up.1', 'https://doi.org/10.1000/MADE.UP.1', 'id'])
def test_a_document_called_by_its_doi_or_its_identifier(ask, which):
    if which == 'id':
        which = json.loads(ask('search', 'zoetrope', '--json').stdout)['documents'][0]['id']
    assert ask('file', which).stdout.strip() == str(ask.place / 'library' / ARTICLE)
    r = ask('bibtex', which)
    assert r.stdout.startswith('@article{Aldermoor2018,\n    author       = {Aldermoor},') and 'only the first author is known' in r.stderr
    assert json.loads(ask('show', which, 'zoetrope').stdout)['doi'] == '10.1000/made.up.1'


def test_what_is_unknown_is_said_and_gives_a_code(ask):
    for words in (('file', '10.1000/none'), ('bibtex', '0' * 12), ('show', ''), ('open', "' OR 1=1 --")):
        r = ask(*words)
        assert r.returncode == 1 and r.stdout == '' and r.stderr.startswith('Unknown document')
    assert ask('search').returncode == 2 and ask('search', 'x', '--kind', 'none').returncode == 2


def test_open_gives_the_page_to_the_viewer(ask, tmp_path):
    seen = tmp_path / 'seen'
    code = f"import sys; sys.argv[0] = 'x'; from interface import documents; documents.show = lambda *given: open({str(seen)!r}, 'w').write(repr([str(g) for g in given])); from library.__main__ import main; main()"
    r = ask('open', '10.1000/made.up.1', '--page', '3', through=(sys.executable, '-B', '-c', code), PYTHONPATH=str(ROOT / 'src'))
    assert r.returncode == 0, r.stderr
    assert seen.read_text() == repr([str(ask.place / 'library' / ARTICLE), '3'])


def test_what_is_there_twice(ask):
    lesson = ask.place / 'library/Top_B/lesson.pdf'
    copy = lesson.with_name('lesson again.pdf')
    assert ask('duplicates').stdout == '0 duplicates: 0 files, 0.00 MB\n'
    copy.write_bytes(lesson.read_bytes())
    try:
        assert ask('update').returncode == 0
        told = ask('duplicates').stdout
        assert told.startswith('1 duplicates: 1 files, ') and 'Top_B/lesson.pdf' in told and 'Top_B/lesson again.pdf' in told
        (group,) = json.loads(ask('duplicates', 'lanterns', '--json').stdout)['groups']
        assert group['kinds'] == ['file'] and json.loads(ask('duplicates', 'zoetrope', '--json').stdout)['total'] == 0
    finally:
        copy.unlink()
        ask('update')


def test_asking_writes_nothing(ask):
    def state():
        return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in ask.place.rglob('*') if p.is_file() and not p.name.endswith(('-shm', '-wal'))}
    before = state()
    for words in (('search', 'zoetrope'), ('duplicates',), ('bibtex', '10.1000/made.up.1'), ('overview',)):
        assert ask(*words).returncode == 0
    assert state() == before


def test_names_then_rename(ask):
    was = ask.place / 'library/Top_B/lesson.pdf'
    content = was.read_bytes()
    assert ask('update').returncode == 0
    told = json.loads(ask('names', '--json').stdout)
    (file,) = [f for f in told if f['place'].endswith('lesson.pdf')]
    assert ARTICLE not in [f['place'] for f in told] and 'lesson.pdf' in ask('names').stdout
    refused = ask('rename', file['id'], '--year', '07', '--title', 'Lanterns')
    assert refused.returncode == 1 and 'four figures' in refused.stderr and was.exists()
    done = ask('rename', file['id'], '--year', '2007', '--author', 'Bly', '--venue', 'ENSSAT', '--title', 'Lanterns: a lesson')
    now = was.with_name('(2007, Bly, ENSSAT) Lanterns - a lesson.pdf')
    assert done.returncode == 0 and str(now) in done.stdout and now.read_bytes() == content and not was.exists()
    assert not [f for f in json.loads(ask('names', '--json').stdout) if f['id'] == file['id']]
    now.rename(was)
    ask('update')


def test_the_list_of_all_then_a_disk_beside_it(ask, tmp_path):
    r = ask('export', '--to', str(tmp_path))
    assert r.returncode == 0 and r.stdout.startswith(f"{ask.place / 'library'}: 2 files, 4 folders, ")
    (packed,), (text,) = tmp_path.glob('*.json'), tmp_path.glob('*.txt')
    assert [f['path'] for f in json.loads(packed.read_text())['list']] == [ARTICLE, 'Top_B/lesson.pdf'] and 'lesson.pdf' in text.read_text()
    disk = tmp_path / 'disk'
    disk.mkdir()
    (disk / 'again.pdf').write_bytes((ask.place / 'library/Top_B/lesson.pdf').read_bytes())
    (disk / 'late.mp3').write_text('late')
    told = ask('compare', str(disk))
    assert told.returncode == 0 and 'Already there                     1' in told.stdout and 'New                               1' in told.stdout
    assert {f['path']: f['state'] for f in json.loads(ask('compare', str(disk), '--json').stdout)['list']} == {'again.pdf': 'same', 'late.mp3': 'new'}
    other = json.loads(ask('compare', str(ask.place / 'library'), str(disk), '--json').stdout)
    assert {f['path']: f['state'] for f in other['list']} == {ARTICLE: 'new', 'Top_B/lesson.pdf': 'same'} and other['folder'] == str(disk)
    for words, why in ((('compare', str(tmp_path / 'away')), 'is not there'), (('export', '--to', str(tmp_path / 'away')), 'cannot be written')):
        r = ask(*words)
        assert r.returncode == 1 and r.stdout == '' and why in r.stderr
