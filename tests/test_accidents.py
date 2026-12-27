"""What may happen to the library while it is read, to the program that reads it and to the index itself. Small PDFs made here."""
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import unicodedata

import pytest

from library import apart, index as index_module, pdf
from library.index import Damaged, Index, NoLibrary
import tinypdf

TEXT = 'Polarisation of light in a long fibre, seen from its far end.\n'
ONE, TWO, ROOT = 'Top_A/(2018, Zhang, ACP) One.pdf', 'Top_B/(2019, Li, OE) Two.pdf', 'root.pdf'


@pytest.fixture
def made(tmp_path):
    library = tmp_path / 'library'
    for name, word in ((ONE, 'Alpha'), (TWO, 'Bravo'), (ROOT, 'Delta')):
        tinypdf.write(library / name, [f'{TEXT}{word} words, a well-known {word}-line.'])
    return Index(tmp_path / 'private', library)


@pytest.fixture
def reads(monkeypatch):
    seen, read = [], pdf.read
    monkeypatch.setattr(pdf, 'read', lambda path, *more: seen.append(os.fsdecode(path)) or read(path, *more))
    return seen


def counts(report):
    return report.added, report.changed, report.removed, report.moved


def paths(index, query='', **more):
    return sorted(d['path'] for d in index.search(query, limit=None, **more).documents)


def meanwhile(monkeypatch, name, happens, after=False):
    """Something happens to this file while Poppler has it, once."""
    read, left = pdf.read, [True]

    def reading(path, *more):
        mine = left and path.endswith(os.fsencode(name))
        if mine and not after:
            happens(left.pop())
        given = read(path, *more)
        if mine and after:
            happens(left.pop())
        return given
    monkeypatch.setattr(pdf, 'read', reading)


# ---------------------------------------------------------------- the library while it is read

def test_a_file_renamed_while_it_is_read_is_read_at_the_next_update(made, monkeypatch):
    meanwhile(monkeypatch, ROOT, lambda _: (made.library / ROOT).rename(made.library / 'renamed.pdf'))
    report = made.update()
    assert (report.added, report.unreadable) == (2, 0) and paths(made) == [ONE, TWO]
    assert counts(made.update()) == (1, 0, 0, 0) and paths(made, 'delta') == ['renamed.pdf']


def test_a_file_that_changes_while_it_is_read_keeps_what_was_known_of_it(made, monkeypatch):
    made.update()
    tinypdf.write(made.library / ROOT, [TEXT + 'Echo words.'])
    meanwhile(monkeypatch, ROOT, lambda _: tinypdf.write(made.library / ROOT, [TEXT + 'Foxtrot words, more of them.']), after=True)
    assert counts(made.update()) == (0, 0, 0, 0) and paths(made, 'delta') == [ROOT] and paths(made, 'echo') == []
    assert counts(made.update()) == (0, 1, 0, 0) and paths(made, 'foxtrot') == [ROOT] and paths(made, 'delta') == []
    (d,) = made.search('foxtrot').documents
    assert d['size'] == (made.library / ROOT).stat().st_size


def test_files_gone_since_they_were_listed_leave_no_line(made):
    def progress(state):
        if state['stage'] == 'read' and not state['done']:
            shutil.rmtree(made.library / 'Top_A')
    report = made.update(progress)
    assert (report.added, report.unreadable) == (2, 0) and paths(made) == [TWO, ROOT]


def test_a_folder_that_can_be_listed_but_not_entered_loses_nothing(made):
    made.update()
    folder = made.library / 'Top_A'
    folder.chmod(0o444)
    try:
        assert counts(made.update()) == (0, 0, 0, 0) and paths(made, 'alpha') == [ONE]
    finally:
        folder.chmod(0o755)


def test_links(made, tmp_path):
    tinypdf.write(tmp_path / 'elsewhere/out.pdf', [TEXT + 'Golf words.'])
    (made.library / 'out.pdf').symlink_to(tmp_path / 'elsewhere/out.pdf')
    (made.library / 'inside.pdf').symlink_to(made.library / ONE)
    for name in ('sandbox', 'private', 'loop.pdf'):
        (made.library / name).symlink_to(name)
    made.update()
    assert paths(made, 'golf') == [] and [d['places'] for d in made.search('alpha').documents] == [[ONE, 'inside.pdf']]
    (made.library / ROOT).unlink()
    (made.library / ROOT).symlink_to(ROOT)
    assert counts(made.update()) == (0, 0, 1, 0), 'a link to itself is nothing: what was there has gone'


def test_the_first_place_that_can_be_opened(made, tmp_path):
    shutil.copy(made.library / ONE, made.library / 'copy.pdf')
    made.update()
    (d,) = made.search('alpha').documents
    (made.library / ONE).chmod(0)
    assert made.file(d['id']) == made.library / 'copy.pdf'
    (made.library / ONE).unlink()
    tinypdf.write(tmp_path / 'elsewhere.pdf', ['Not of the library'])
    (made.library / ONE).symlink_to(tmp_path / 'elsewhere.pdf')
    assert made.file(d['id']) == made.library / 'copy.pdf'


def test_a_name_made_of_signs_only(made):
    for name in ('\U0001f600.pdf', '\U0001f600/\U0001f601.pdf', '_.pdf'):
        tinypdf.write(made.library / name, [f'{TEXT}Hotel words {name.encode().hex()}.'])
    made.update()
    titles = [d['title'] for d in made.search('hotel').documents]
    assert len(titles) == 3 and all(titles) and max(map(max, titles)) <= '\uffff'


# ---------------------------------------------------------------- folders left out

def test_a_folder_left_out_comes_back_without_being_read_again(made, reads):
    made.update()
    ids = {d['path']: d['id'] for d in made.search('').documents}
    made.left_out = ['Top_A']
    assert counts(made.update()) == (0, 0, 1, 0) and counts(made.update()) == (0, 0, 0, 0)
    view = made.overview()
    assert paths(made) == [TWO, ROOT] and paths(made, 'alpha') == [] and (view['documents'], view['files']) == (2, 2) and made.search('').total == 2
    assert made.document(ids[ONE]) is None and made.file(ids[ONE]) is None
    made.left_out = []
    assert counts(made.update()) == (1, 0, 0, 0) and len(reads) == 3
    assert {d['path']: d['id'] for d in made.search('').documents} == ids and paths(made, 'alpha') == [ONE]


def test_a_file_changed_in_a_folder_left_out(made, reads):
    made.update()
    made.left_out = ['Top_A']
    made.update()
    tinypdf.write(made.library / ONE, [TEXT + 'India words.'])
    made.left_out = []
    assert counts(made.update()) == (1, 0, 0, 0) and len(reads) == 4 and paths(made, 'india') == [ONE] and paths(made, 'alpha') == []


def test_a_folder_left_out_then_deleted_leaves_the_index(made):
    made.update()
    made.left_out = ['Top_A', 'Top_B']
    made.update()
    shutil.rmtree(made.library / 'Top_A')
    assert counts(made.update()) == (0, 0, 0, 0)
    (made.library / ROOT).unlink()
    assert counts(made.update()) == (0, 0, 1, 0)            # every folder that remains is left out: this is a choice, not a disk away
    with made._reading() as db:
        assert [row[0] for row in db.execute('SELECT path FROM file')] == [os.fsencode(TWO)] and db.execute('SELECT count(*) FROM document').fetchone() == (1,)


def test_a_folder_whose_accents_are_written_apart_is_left_out(made):
    tinypdf.write(made.library / unicodedata.normalize('NFD', 'Été/a.pdf'), [TEXT + 'Juliet words.'])
    made.left_out = ['Été']
    made.update()
    assert paths(made, 'juliet') == []
    made.left_out = [unicodedata.normalize('NFD', 'Été')]
    made.update()
    assert paths(made, 'juliet') == []


# ---------------------------------------------------------------- the program that reads

def in_its_place(monkeypatch, folder, does):
    folder.mkdir(exist_ok=True)
    (folder / 'pdftotext').write_text(f'#!/bin/sh\n{does}\n')
    (folder / 'pdftotext').chmod(0o755)
    monkeypatch.setenv('PATH', f'{folder}:{os.environ["PATH"]}')


def test_a_program_that_fails_on_a_changed_file_takes_nothing_away(made, monkeypatch, tmp_path):
    made.update()
    tinypdf.write(made.library / ROOT, [TEXT + 'Echo words.'])
    path = os.environ['PATH']
    in_its_place(monkeypatch, tmp_path / 'bin', 'kill -9 $$')
    assert counts(made.update()) == (0, 0, 0, 0) and paths(made, 'delta') == [ROOT] and made.search('', state='unreadable').total == 0
    monkeypatch.setenv('PATH', path)
    assert counts(made.update()) == (0, 1, 0, 0) and paths(made, 'echo') == [ROOT]


@pytest.mark.parametrize('does', ['kill -9 $$', 'kill -15 $$', 'exit 127'])
def test_a_program_that_fails_says_nothing_of_the_document(made, monkeypatch, tmp_path, does):
    path = os.environ['PATH']
    in_its_place(monkeypatch, tmp_path / 'bin', does)
    assert made.update().unreadable == 3
    before = {d['path']: (d['id'], d['reason']) for d in made.search('').documents}
    assert {reason for _, reason in before.values()} == {'the program that reads it failed'}
    monkeypatch.setenv('PATH', path)
    made.update()                                            # tried again, although no file has changed
    assert {d['path']: (d['id'], d['reason']) for d in made.search('').documents} == {p: (i, None) for p, (i, _) in before.items()}


def test_the_program_that_reads_dies_with_the_update(made, monkeypatch, tmp_path):
    in_its_place(monkeypatch, tmp_path / 'bin', f'echo $$ >> {tmp_path}/pids\nwhile :; do :; done')
    update = subprocess.Popen([sys.executable, '-B', '-m', 'library', 'update'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              env=os.environ | {'PYTHONPATH': str(Path(pdf.__file__).parents[1]), 'BIB_PRIVATE': str(made.place), 'BIB_LIBRARY': str(made.library)})
    pids, until = tmp_path / 'pids', time.monotonic() + 20
    while time.monotonic() < until and not (pids.exists() and pids.read_text().count('\n') >= 2):
        time.sleep(0.02)
    update.send_signal(signal.SIGKILL)
    update.wait()
    left = [int(p) for p in pids.read_text().split()]
    assert len(left) >= 2
    while time.monotonic() < until and any(map(alive, left)):
        time.sleep(0.05)
    try:
        assert not any(map(alive, left))
    finally:
        for pid in filter(alive, left):
            os.kill(pid, signal.SIGKILL)


def alive(pid):
    try:
        return Path(f'/proc/{pid}/stat').read_text().rpartition(') ')[2][0] != 'Z'
    except OSError:
        return False


def test_a_page_of_signs_is_mended_in_time_and_the_wish_to_stop_is_heard():
    for page in ('.' * 200000, '-' * 200000, 'a-' * 100000, ' \n' * 100000, '10.1000/' + '(' * 200000, '(2017 ' * 40000):
        begun = time.monotonic()
        pdf.doi_in([page], page), pdf.mend([page]), pdf.years_in([page], None), pdf.pairs_in([page]), pdf.owned(page[:2000], page[:2000], [page])
        assert time.monotonic() - begun < 3, page[:8]
    with pytest.raises(pdf.Stopped):
        pdf.mend([TEXT] * 3, lambda: True)


# ---------------------------------------------------------------- the index

def test_the_identifier_outlives_an_update_that_was_stopped(made, monkeypatch):
    made.update()
    (d,) = made.search('delta').documents
    read = pdf.read

    def stopped_at_the_other(path, *more):
        if path.endswith(os.fsencode(ONE)):
            time.sleep(0.7)
            raise pdf.Stopped
        return read(path, *more)
    monkeypatch.setattr(pdf, 'read', stopped_at_the_other)
    for word in ('Kilo', 'Lima'):                            # read, then stopped before the update ends: twice
        for name in (ONE, ROOT):
            tinypdf.write(made.library / name, [f'{TEXT}{word} words of {name}.'])
        report = made.update()
        assert report.stopped and report.changed == 1
    monkeypatch.setattr(pdf, 'read', read)
    assert counts(made.update()) == (0, 1, 0, 0)
    assert paths(made, 'lima') == [ONE, ROOT] and len(paths(made)) == 3
    assert [x['id'] for x in made.search('lima').documents if x['path'] == ROOT] == [d['id']]


def spoil(index):
    """The pages of the file overwritten, but the first ones."""
    index.close()
    with open(index.place / 'index.sqlite3', 'r+b') as file:
        size = file.seek(0, 2)
        file.seek(4096)
        file.write(b'\xa5' * (size - 4096))


@pytest.mark.parametrize('kind', [Index, apart.Index])
def test_a_damaged_index_is_made_again(made, kind):
    made.update()
    spoil(made)
    index = kind(made.place, made.library)
    assert counts(index.update()) == (3, 0, 0, 0) and paths(index, 'alpha') == [ONE] and index.overview()['documents'] == 3
    index.close()


def test_a_question_to_a_damaged_index_says_so_and_the_next_update_makes_it_again(made):
    made.update()
    spoil(made)
    for ask in (lambda: made.search('alpha'), made.overview, lambda: made.document('0' * 12), lambda: made.file('0' * 12)):
        with pytest.raises(Damaged):
            ask()
    assert counts(made.update()) == (3, 0, 0, 0) and paths(made, 'alpha') == [ONE]
    assert sorted(p.name for p in made.place.iterdir() if not p.name.startswith('index.sqlite3-')) == ['index.lock', 'index.sqlite3']


def test_a_damage_that_an_update_does_not_meet_is_mended_by_the_next_one(made):
    made.update()
    with sqlite3.connect(made.place / 'index.sqlite3') as db:
        db.execute("UPDATE page SET text = x'00'")
    db.close()
    with pytest.raises(Damaged):
        made.search('alpha')
    assert counts(made.update()) == (3, 0, 0, 0) and paths(made, 'alpha') == [ONE]


def test_an_index_cut_under_a_program_that_searches_it_says_so_too(made):
    made.update()
    assert paths(made, 'alpha') == [ONE]
    kept = (made.place / 'index.sqlite3').read_bytes()
    with open(made.place / 'index.sqlite3', 'r+b') as file:
        file.truncate(0)
        file.write(kept[:8192])
    with pytest.raises(Damaged):
        made.search('alpha')
    assert counts(made.update()) == (3, 0, 0, 0) and paths(made, 'alpha') == [ONE]


def test_the_compounds_of_a_document_leave_with_it(made):
    def known():
        with made._reading() as db:
            return dict(db.execute('SELECT joined, documents FROM compound'))
    made.update()
    assert known() == {'wellknown': 3, 'alphaline': 1, 'bravoline': 1, 'deltaline': 1}
    (made.library / ROOT).unlink()
    made.update()
    assert known() == {'wellknown': 2, 'alphaline': 1, 'bravoline': 1}


def test_a_library_without_a_pdf_says_so(made):
    for name in (ONE, TWO, ROOT):
        (made.library / name).unlink()
    with pytest.raises(NoLibrary, match='No PDF in the library'):
        made.update()
