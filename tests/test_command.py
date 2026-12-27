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
