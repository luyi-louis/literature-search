"""The index follows the library, reads once, survives a kill, and leaves the library as it was. Small PDFs made here."""
from dataclasses import replace
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import types
import unicodedata

import pytest

from library import index as index_module
from library import pdf
from library.index import Busy, Index, NoLibrary, NoPoppler, Report
import tinypdf

TEXT = 'Polarisation of light in a long fibre, seen from its far end.\n'
ARTICLE = 'Top_A/X_Articles/(2018, Zhang, ACP) Light in a fibre.pdf'


@pytest.fixture
def made(tmp_path):
    library = tmp_path / 'library'
    tinypdf.write(library / ARTICLE, [TEXT + 'Alpha words.', 'Bravo words. ' + TEXT])
    tinypdf.write(library / 'Top_B/Y_Courses/lesson.pdf', [TEXT + 'Charlie words.'])
    tinypdf.write(library / 'root.pdf', [TEXT + 'Delta words.'])
    return Index(tmp_path / 'private', library)


@pytest.fixture
def reads(monkeypatch):
    """The files given to Poppler, as they come."""
    seen, read = [], pdf.read
    monkeypatch.setattr(pdf, 'read', lambda path, *more: seen.append(os.fsdecode(path)) or read(path, *more))
    return seen


def counts(report):
    return report.added, report.changed, report.removed, report.moved


def found(index, query, **more):
    return sorted(d['path'] for d in index.search(query, **more).documents)


def picture(folder):
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(folder.rglob('*'))}


def test_the_library_is_left_as_it_was_and_nothing_is_read_twice(made, reads):
    before = picture(made.library)
    assert counts(made.update()) == (3, 0, 0, 0)
    assert len(reads) == 3 and found(made, 'charlie') == ['Top_B/Y_Courses/lesson.pdf']
    assert replace(made.update(), seconds=0) == Report()
    assert len(reads) == 3 and picture(made.library) == before
    made.close()
    assert sorted(p.name for p in made.place.iterdir()) == ['index.lock', 'index.sqlite3']


def test_before_the_first_update(tmp_path):
    index = Index(tmp_path / 'private', tmp_path / 'nowhere')
    assert index.search('light').total == 0 and index.document('0' * 12) is None and index.bibtex('x') is None and index.file('x') is None
    view = index.overview()
    assert view['documents'] == view['files'] == 0 and view['updated'] is None and view['kinds'] == []
    assert not (tmp_path / 'private').exists()


def test_a_library_away_takes_nothing_out(made, tmp_path):
    made.update()
    away = made.library.rename(tmp_path / 'away')
    with pytest.raises(NoLibrary):
        made.update()
    made.library.mkdir()                            # the empty folder of a disk that is not mounted
    with pytest.raises(NoLibrary):
        made.update()
    assert made.overview()['documents'] == 3
    made.library.rmdir()
    away.rename(made.library)
    assert counts(made.update()) == (0, 0, 0, 0)


def test_a_file_moved_or_renamed_keeps_its_text_and_its_identifier(made, reads):
    made.update()
    (before,) = made.search('alpha').documents
    target = made.library / 'Top_B/Y_Books/(2019, Li, Wiley) Another name.pdf'
    target.parent.mkdir()
    (made.library / ARTICLE).rename(target)
    report = made.update()
    assert counts(report) == (0, 0, 0, 1) and len(reads) == 3
    (after,) = made.search('alpha').documents
    assert after['id'] == before['id'] and (after['title'], after['authors'], after['year'], after['kind']) == ('Another name', 'Li', 2019, 'book')
    assert found(made, 'title:light') == [] and found(made, 'title:another') == [after['path']]
    # copied elsewhere with a new date, the first one deleted: the content says it is the same
    copy = made.library / 'copy.pdf'
    copy.write_bytes(target.read_bytes())
    target.unlink()
    assert counts(made.update()) == (0, 0, 0, 1) and len(reads) == 3 and made.search('alpha').documents[0]['id'] == before['id']


def test_a_new_date_on_the_same_content_reads_nothing(made, reads):
    made.update()
    os.utime(made.library / 'root.pdf', (1e9, 1e9))
    assert counts(made.update()) == (0, 0, 0, 0) and len(reads) == 3
    (d,) = made.search('delta').documents
    assert made.document(d['id'])['modified'] == '2001-09-09'


def test_a_file_that_changes_keeps_its_identifier(made, reads):
    made.update()
    (before,) = made.search('delta').documents
    tinypdf.write(made.library / 'root.pdf', [TEXT + 'Echo words.', TEXT])
    assert counts(made.update()) == (0, 1, 0, 0) and len(reads) == 4
    assert found(made, 'delta') == [] and made.search('echo').documents[0] | {'passages': 0} == before | {'pages': 2, 'size': (made.library / 'root.pdf').stat().st_size, 'passages': 0}


def test_a_deleted_file_leaves_no_word(made):
    made.update()
    (made.library / 'root.pdf').unlink()
    assert counts(made.update()) == (0, 0, 1, 0)
    db = sqlite3.connect(made.place / 'index.sqlite3')
    assert found(made, 'delta') == [] and made.overview()['documents'] == 2
    assert [db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('document', 'file', 'page', 'body', 'card')] == [2, 2, 3, 3, 2]
    db.close()


def test_the_same_content_in_several_places_is_one_document(made, reads):
    second = 'Top_B/Y_Courses/twice.pdf'
    shutil.copy(made.library / ARTICLE, made.library / second)
    assert counts(made.update()) == (4, 0, 0, 0)
    (d,) = made.search('alpha').documents
    assert d['places'] == [ARTICLE, second] and d['kind'] == 'article' and d['authors'] == 'Zhang'      # the place that says most is first
    assert made.overview()['several'] == 1 and made.overview()['files'] == 4 and made.overview()['documents'] == 3
    assert found(made, '', state='several') == [ARTICLE]
    (made.library / ARTICLE).unlink()
    assert counts(made.update()) == (0, 0, 1, 0)
    (left,) = made.search('alpha').documents
    assert left['id'] == d['id'] and left['places'] == [second] and left['title'] == 'twice' and left['authors'] is None
    # one of two places changes: two documents, the one that stays keeps the identifier
    shutil.copy(made.library / second, made.library / 'third.pdf')
    made.update()
    tinypdf.write(made.library / 'third.pdf', [TEXT + 'Foxtrot words.'])
    assert counts(made.update()) == (0, 1, 0, 0)
    assert made.search('alpha').documents[0]['id'] == d['id'] != made.search('foxtrot').documents[0]['id']


def test_what_cannot_be_read_is_a_line_with_its_reason(made):
    write = lambda name, data: (made.library / name).write_bytes(data)
    write('broken.pdf', tinypdf.build(['x' * 500])[:300])
    write('text.pdf', b'only text')
    write('empty.pdf', b'')
    write('empty too.pdf', b'')
    tinypdf.write(made.library / 'locked.pdf', [TEXT], password='abc')
    tinypdf.write(made.library / 'scan.pdf', [None, None])
    write('closed.pdf', tinypdf.build([TEXT + 'Golf words.']))
    (made.library / 'closed.pdf').chmod(0)
    (made.library / 'link to nothing.pdf').symlink_to('nothing')
    os.mkfifo(made.library / 'pipe.pdf')
    report = made.update()
    assert (report.added, report.unreadable, report.no_text) == (10, 6, 1)
    reasons = {d['path']: d['reason'] for d in made.search('', state='unreadable', limit=None).documents}
    assert reasons == {'broken.pdf': 'damaged', 'text.pdf': 'not a PDF', 'empty.pdf': 'empty', 'empty too.pdf': 'empty', 'locked.pdf': 'encrypted',
                       'closed.pdf': 'cannot be opened'}
    (scan,) = made.search('', state='no_text').documents
    assert (scan['path'], scan['pages'], scan['state'], scan['reason']) == ('scan.pdf', 2, 'no_text', None)
    assert found(made, 'locked') == ['locked.pdf']                          # by its name
    ids = {d['path']: d['id'] for d in made.search('', limit=None).documents}
    assert counts(made.update()) == (0, 0, 0, 0)                            # nothing new, although two are tried again
    assert ids == {d['path']: d['id'] for d in made.search('', limit=None).documents}
    (made.library / 'closed.pdf').chmod(0o600)
    made.update()
    assert found(made, 'golf') == ['closed.pdf'] and made.search('golf').documents[0]['id'] == ids['closed.pdf']


def test_letters_that_make_no_word(tmp_path):
    lines = '\n'.join(['xqzt vrnk plmw gthj'] * 40)
    reading = pdf.read(tinypdf.write(tmp_path / 'a.pdf', [lines, lines, lines]))
    assert (reading.state, reading.reason, reading.count) == ('no_text', 'no word in its letters', 3)
    lines += '\nthe light of the lamp'
    assert pdf.read(tinypdf.write(tmp_path / 'b.pdf', [lines, lines, lines])).state == 'ok'


@pytest.fixture
def endless(made, monkeypatch):
    """A pdftotext that never ends."""
    slow = made.place.parent / 'bin'
    slow.mkdir()
    (slow / 'pdftotext').write_text('#!/bin/sh\nwhile :; do :; done\n')
    (slow / 'pdftotext').chmod(0o755)
    monkeypatch.setenv('PATH', f'{slow}:{os.environ["PATH"]}')


def test_stopped_while_a_long_file_is_read(made, endless):
    start = time.monotonic()
    report = made.update(stop=lambda: time.monotonic() > start + 1)
    assert report.stopped and report.added == 0 and time.monotonic() - start < 30


def test_a_file_too_long_to_read(made, endless, monkeypatch):
    monkeypatch.setattr(pdf, 'read', lambda path, stop, read=pdf.read: read(path, stop, limit=1))
    start = time.monotonic()
    assert made.update().unreadable == 3 and time.monotonic() - start < 60
    assert {d['reason'] for d in made.search('', limit=None).documents} == {'too long to read'}


@pytest.fixture
def windows(monkeypatch):
    """The modules that Windows lacks taken away, its lock imitated: the engine's other branches run, Windows itself is not tried."""
    import fcntl
    start = subprocess.Popen
    lock = types.SimpleNamespace(LK_NBLCK=2, locking=lambda file, how, size: fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB))
    monkeypatch.setattr(index_module, 'fcntl', None)
    monkeypatch.setattr(index_module, 'msvcrt', lock, raising=False)
    monkeypatch.setattr(pdf, 'resource', None)
    monkeypatch.setattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0x4000, raising=False)
    monkeypatch.setattr(subprocess, 'Popen', lambda command, creationflags=0, **more: start(command, **more) if all(isinstance(c, str) for c in command) else 1 / 0)


def test_the_branches_for_windows(made, windows):
    assert counts(made.update()) == (3, 0, 0, 0) and found(made, 'charlie') == ['Top_B/Y_Courses/lesson.pdf']
    assert replace(made.update(), seconds=0) == Report()
    with pytest.raises(Busy):
        made.update(progress=lambda state: Index(made.place, made.library).update())


def test_a_file_too_long_to_read_on_windows(made, endless, windows, monkeypatch):
    monkeypatch.setattr(pdf, 'read', lambda path, stop, read=pdf.read: read(path, stop, limit=1))
    assert made.update().unreadable == 3
    assert {d['reason'] for d in made.search('', limit=None).documents} == {'too long to read'}


def test_the_engine_is_imported_without_what_windows_lacks():
    code = "import subprocess, sys, types; sys.modules.update(fcntl=None, resource=None, msvcrt=types.ModuleType('msvcrt')); import library.index, library.pdf"
    subprocess.run([sys.executable, '-B', '-c', code], check=True, env={**os.environ, 'PYTHONPATH': str(Path(pdf.__file__).parents[1])})


def test_one_odd_file_does_not_stop_the_others(made, monkeypatch):
    read = pdf.read

    def odd(path, *more):
        if path.endswith(b'root.pdf'):
            raise ValueError
        return read(path, *more)

    monkeypatch.setattr(pdf, 'read', odd)
    report = made.update()
    assert (report.added, report.unreadable) == (3, 1) and made.search('', state='unreadable').documents[0]['reason'] == 'ValueError while reading'


def test_without_poppler_nothing_is_said_of_the_files(made, monkeypatch, tmp_path):
    monkeypatch.setenv('PATH', str(tmp_path))
    with pytest.raises(NoPoppler):
        made.update()
    assert not made.place.exists()


def test_dates_of_another_age(made):
    os.utime(made.library / 'root.pdf', (-1e9, -1e9))
    os.utime(made.library / ARTICLE, ns=(0, 2 ** 63 + 10 ** 18))
    made.update()
    assert {made.document(d['id'])['modified'][:2] for d in made.search('').documents} == {'19', '22', '20'}
    assert counts(made.update()) == (0, 0, 0, 0)


def test_what_is_left_out(made):
    for place in ('._shadow.pdf', '.hidden/a.pdf', 'Top_A/private/a.pdf', 'Top_A/sandbox-old/a.pdf', 'to-be-processed-later/x/a.pdf', 'node_modules/a.pdf',
                  '.git/a.pdf', 'notes.txt'):
        tinypdf.write(made.library / place, [TEXT + 'Hotel words.'])
    tinypdf.write(made.library / 'Top_A/private matters.PDF', [TEXT + 'India words.'])
    (made.library / 'folder.pdf').mkdir()
    made.update()
    assert found(made, 'hotel') == [] and found(made, 'india') == ['Top_A/private matters.PDF'] and made.overview()['files'] == 4
    made.left_out = ['Top_A']
    assert counts(made.update()) == (0, 0, 2, 0)
    assert found(made, 'polarisation') == ['Top_B/Y_Courses/lesson.pdf', 'root.pdf']


def test_a_folder_that_closes_loses_nothing(made):
    made.update()
    folder = made.library / 'Top_A/X_Articles'
    folder.chmod(0)
    try:
        assert counts(made.update()) == (0, 0, 0, 0) and found(made, 'alpha') == [ARTICLE]
    finally:
        folder.chmod(0o755)


def test_odd_names(made):
    composed = 'Été à Çà/(2020, Müller, OE) Été.pdf'
    tinypdf.write(made.library / unicodedata.normalize('NFD', composed), [TEXT + 'Juliet words.'])
    names = ["it's; \"quoted\" -- (x) 100%.pdf", 'new\nline.pdf', '-dash.pdf', '--help.pdf', '%s {0} #1 ?q=é&a.pdf', '日本語.pdf', ' .pdf', 'a' * 240 + '.pdf']
    for name in names:
        tinypdf.write(made.library / name, [TEXT + 'Juliet words. ' + str(names.index(name))])
    raw = os.fsencode(made.library) + b'/not \xe9\xff utf-8.pdf'
    Path(os.fsdecode(raw)).write_bytes(tinypdf.build([TEXT + 'Juliet words. x']))
    assert counts(made.update()) == (13, 0, 0, 0)
    documents = made.search('juliet', limit=None).documents
    assert len(documents) == 10 and {composed, 'not \ufffd\ufffd utf-8.pdf', *names} == {d['path'] for d in documents}
    for d in documents:
        assert d['title'] and made.file(d['id']).read_bytes().startswith(b'%PDF')
    assert found(made, 'ete author:muller') == [composed] == found(made, 'juliet', folder='Été à Çà')
    assert counts(made.update()) == (0, 0, 0, 0)


def test_a_file_is_reached_by_its_identifier_as_long_as_one_place_is_there(made):
    shutil.copy(made.library / ARTICLE, made.library / 'copy.pdf')
    made.update()
    (d,) = made.search('alpha').documents
    assert made.file(d['id']) == made.library / ARTICLE
    (made.library / ARTICLE).unlink()
    assert made.file(d['id']) == made.library / 'copy.pdf'
    (made.library / 'copy.pdf').unlink()
    assert made.file(d['id']) is None and made.file('../../etc/passwd') is None


def test_stopped_then_taken_up_again(made, reads):
    for i in range(12):
        tinypdf.write(made.library / f'more/{i}.pdf', [TEXT + f'Number {i}.'])
    states = []
    report = made.update(progress=states.append, stop=lambda: len(states) > 5)
    assert report.stopped and 3 <= report.added < 15 and made.overview()['updated'] is None
    assert made.overview()['documents'] == report.added                     # what was read serves already
    first = len(reads)
    again = made.update(progress=states.append)
    assert not again.stopped and report.added + again.added == 15 and len(reads) <= first + again.added and made.overview()['updated']
    assert states[0] == {'stage': 'look', 'done': 0, 'total': 0} and states[-1] == {'stage': 'read', 'done': again.added, 'total': again.added}


def test_killed_in_the_middle(made):
    """The process dies by SIGKILL while it reads: the index is whole, and the next update reads the rest only."""
    for i in range(60):
        tinypdf.write(made.library / f'more/{i}.pdf', [TEXT + f'Number {i}.', TEXT])
    source = Path(index_module.__file__).parents[1]
    run = subprocess.Popen([sys.executable, '-B', '-m', 'library', 'update'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env=os.environ | {'PYTHONPATH': str(source), 'BIB_PRIVATE': str(made.place), 'BIB_LIBRARY': str(made.library)})
    until = time.monotonic() + 30
    while made.overview()['documents'] < 5 and time.monotonic() < until:
        time.sleep(0.01)
    run.send_signal(signal.SIGKILL)
    run.wait()
    there = made.overview()['documents']
    assert 5 <= there < 63 and made.overview()['updated'] is None
    report = made.update()
    assert report.added == 63 - there and made.overview()['documents'] == 63 == made.search('polarisation').total
    db = sqlite3.connect(made.place / 'index.sqlite3')
    assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',) and db.execute('SELECT count(*) FROM page').fetchone() == (60 * 2 + 4,)
    db.execute("INSERT INTO body (body) VALUES ('integrity-check')")
    db.close()


def test_one_update_at_a_time_and_searches_meanwhile(made):
    for i in range(20):
        tinypdf.write(made.library / f'more/{i}.pdf', [TEXT + f'Number {i}.'])
    second = Index(made.place, made.library)
    refused, answers, errors = [], [], []

    def progress(state):
        if state['done'] == 3:
            with pytest.raises(Busy):
                second.update()
            refused.append(True)

    def ask():
        try:
            while not over.is_set():
                answers.append(made.search('polarisation').total)
                made.overview()
        except Exception as error:
            errors.append(error)

    over = threading.Event()
    asking = [threading.Thread(target=ask) for _ in range(6)]
    for t in asking:
        t.start()
    report = made.update(progress=progress)
    over.set()
    for t in asking:
        t.join()
    assert refused == [True] and errors == [] and report.added == 23
    assert max(answers) <= 23 and made.search('polarisation').total == 23


def test_a_file_that_is_no_index_is_made_again(made):
    made.place.mkdir()
    (made.place / 'index.sqlite3').write_bytes(b'nothing of the kind' * 1000)
    assert made.search('alpha').total == 0
    assert made.update().added == 3 and found(made, 'alpha') == [ARTICLE]


def test_an_index_of_another_version_is_made_again(made, monkeypatch):
    made.update()
    ids = {d['path']: d['id'] for d in made.search('').documents}
    monkeypatch.setattr(index_module, 'VERSION', index_module.VERSION + 1)
    assert made.search('alpha').total == 0
    assert made.update().added == 3 and {d['path']: d['id'] for d in made.search('').documents} == ids


def test_an_index_deleted_while_the_program_runs(made):
    made.update()
    assert made.search('').total == 3
    for end in ('', '-wal', '-shm'):
        (made.place / f'index.sqlite3{end}').unlink(missing_ok=True)
    assert made.search('').total == 0
    (made.library / 'root.pdf').unlink()
    assert made.update().added == 2 and made.search('').total == 2


def test_overview(made):
    tinypdf.write(made.library / 'Top_A/X_Articles/(2020, Bo, OE) Other.pdf', [TEXT, TEXT, TEXT])
    made.update()
    view = made.overview()
    assert view == {'documents': 4, 'files': 4, 'pages': 7, 'size': sum(p.stat().st_size for p in made.library.rglob('*.pdf')),
                    'kinds': [{'value': 'article', 'count': 2}, {'value': 'course', 'count': 1}, {'value': 'other', 'count': 1}],
                    'folders': [{'value': 'Top_A', 'count': 2}, {'value': '', 'count': 1}, {'value': 'Top_B', 'count': 1}],
                    'years': [{'value': 2020, 'count': 1}, {'value': 2018, 'count': 1}, {'value': None, 'count': 2}],
                    'no_text': 0, 'unreadable': 0, 'several': 0, 'twins': 0, 'spare': 0, 'updated': view['updated'], 'library': str(made.library)}
    assert view['updated'].startswith('20') and len(view['updated']) == 19


# ---------------------------------------------------------------- the text of a page

def test_the_words_of_a_page_are_mended(tmp_path):
    path = tinypdf.write(tmp_path / 'a.pdf', ['A disper-\nsion of real-\ntime signals in \ufb01bres, th\xe9orie g\xe9n\xe9rale', None,
                                             'Light is real-time here, real-time there, and \ufb02ows over 5 \xb5m'], title='Un t\xeetre', author='M\xfcller')
    reading = pdf.read(path)
    assert reading.pages == ['A dispersion of real-time signals in fibres, th\xe9orie g\xe9n\xe9rale', '', 'Light is real-time here, real-time there, and flows over 5 \u03bcm']
    assert (reading.state, reading.count, reading.title, reading.authors, reading.doi) == ('ok', 3, 'Un t\xeetre', 'M\xfcller', None)


@pytest.mark.parametrize('page, line', [
    ('\U0001d438 = \U0001d6fd\u2082', 'E = \u03b22'), ('x\u0302 and e\u0301', 'x and \xe9'), ('a\x00b\x07c\ud800d', 'a b c d'), ('\uf0b7Point', 'Point'),
    ('soft\u00adly', 'softly'), ('soft\u00ad\nly', 'softly'), ('x-\n1', 'x- 1'),
    ('Wellknown, well-known, well-known', 'Well-known, well-known, well-known'), ('wellknown, wellknown, well-known', 'wellknown, wellknown, well-known'),
    ('\U0001f600ok', 'ok'), ('', '')])
def test_letters(page, line):
    assert pdf.mend([page]) == [line]


def test_a_font_that_gives_numbers_for_letters():
    page = 'The light of the lamp is seen in the fibre and by the eye; we are glad of that, as it is what the page was made for.\nEnd'
    shifted = ''.join(c if c == '\n' else chr(ord(c) - 29) for c in page)
    assert shifted.startswith('7KH') and pdf.mend([shifted, page]) == [page.replace('\n', ' ')] * 2


@pytest.mark.parametrize('first, data, doi', [
    ('Title\ndoi: 10.1109/JLT.2018.1234567\nText', '', '10.1109/JLT.2018.1234567'),
    ('Title\nText', 'Journal;2018;10.1109/JLT.2018.1234567', '10.1109/JLT.2018.1234567'),
    ('Title\nhttps://doi.org/10.1364/OE.26.012345.\n' + 'Text\n' * 90, '10.1109/JLT.2018.1 10.1364/oe.26.012345', '10.1364/OE.26.012345'),
    ('Title\n' + 'Text\n' * 90 + 'Digital Object Identifier 10.1109/JLT.2018.1234567', '', '10.1109/JLT.2018.1234567'),
    ('Title\ndoi: 10.1109/JLT.2018.1234567 and doi: 10.1364/OE.26.012345', '10.1364/OE.26.012345', '10.1364/OE.26.012345'),
    # in doubt, none
    ('Title\ndoi: 10.1109/JLT.2018.1234567\nText', '10.1109/JLT.2018.7654321', None),
    ('Title\n' + 'Text\n' * 90 + 'as shown in 10.1109/JLT.2018.1234567', '', None),
    ('Title\ndoi: 10.1109/JLT.2018.1234567 and doi: 10.1364/OE.26.012345\nText', '', None),
    ('Title\nReferences\n[1] A, doi: 10.1109/JLT.2018.1234567', '', None), ('Title\n5. References\nA. Author, doi: 10.1109/JLT.2018.1234567', '', None),
    ('Title\n1. A. Author, doi:10.1109/JLT.2018.1234567', '', None),
    ('Title\ndoi: 10.1109/JLT.2018.\n1234567', '', None),
    ('Title\ndoi: 10.1109/', '', None), ('Section 10.1234 and 10.12/x', '', None),
    ('Title', 'https://doi.org/10.1364/OA_License_v1#VOR', None),
    ('Title', '10.1016/S0031-0182(01)00496-5', '10.1016/S0031-0182(01)00496-5'), ('Title (10.1016/abc)\n' + 'Text\n' * 20, '', '10.1016/abc'),
])
def test_doi(first, data, doi):
    assert pdf.doi_in([first, 'doi: 10.1000/of.page.two'], data) == doi


def test_the_doi_of_the_metadata(tmp_path):
    xmp = '<x:xmpmeta xmlns:x="adobe:ns:meta/"><prism:doi>10.1364/OE.26.012345</prism:doi></x:xmpmeta>'
    assert pdf.read(tinypdf.write(tmp_path / 'a.pdf', ['A page'], xmp=xmp)).doi == '10.1364/OE.26.012345'
    assert pdf.read(tinypdf.write(tmp_path / 'b.pdf', ['A page'], subject='J. 10.1364/OE.26.012345')).doi == '10.1364/OE.26.012345'
