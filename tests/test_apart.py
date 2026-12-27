"""The update in a process of its own: it says the same, stops when asked, and does not outlive the program that started it."""
from dataclasses import replace
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from interface.settings import Settings
from library import apart, index, pdf
from library.apart import Busy, Index, NoLibrary
import tinypdf

SRC = Path(apart.__file__).resolve().parents[1]


@pytest.fixture
def made(tmp_path):
    library = tmp_path / 'library'
    for n in range(6):
        tinypdf.write(library / f'Top_{n % 2}/X_Articles/(2018, Zhang, ACP) Paper {n}.pdf', [f'Polarisation of light in a long fibre, paper number{n}.'])
    return Index(tmp_path / 'private', library)


@pytest.fixture
def endless(tmp_path, monkeypatch):
    """A pdftotext that never ends."""
    folder = tmp_path / 'bin'
    folder.mkdir()
    (folder / 'pdftotext').write_text('#!/bin/sh\nexec sleep 1000\n')
    (folder / 'pdftotext').chmod(0o755)
    monkeypatch.setenv('PATH', f'{folder}:{os.environ["PATH"]}')


def test_the_same_as_in_this_process(made, tmp_path, monkeypatch):
    here, steps, there = index.Index(tmp_path / 'other', made.library), [], []
    first = here.update(steps.append)
    monkeypatch.setattr(pdf, 'read', None)                          # nothing is read here
    assert replace(made.update(there.append), seconds=0) == replace(first, seconds=0) and first.added == 6
    assert there == steps and there[-1] == {'stage': 'read', 'done': 6, 'total': 6}
    assert [(d['id'], d['path']) for d in made.search('fibre').documents] == [(d['id'], d['path']) for d in here.search('fibre').documents]
    made.left_out = ['Top_1']
    assert made.update().removed == 3 and made.search('fibre').total == 3


def test_refused_as_in_this_process(made, tmp_path, capfd):
    with pytest.raises(Busy):
        index.Index(made.place, made.library).update(lambda state: made.update())
    with pytest.raises(NoLibrary, match='nowhere'):
        Index(tmp_path / 'private', tmp_path / 'nowhere').update()
    (tmp_path / 'a file').write_text('')
    with pytest.raises(RuntimeError):
        Index(tmp_path / 'a file', made.library).update()
    assert 'Error' in capfd.readouterr().err                        # its trace went to the console


def test_stopped_during_a_long_file(made, endless):
    begun = threading.Event()
    threading.Timer(1, begun.set).start()
    start = time.monotonic()
    report = made.update(stop=begun.is_set)
    assert report.stopped and report.added == 0 and time.monotonic() - start < 20


def test_it_ends_with_the_program_that_started_it(made, endless):
    code = f'import sys; sys.path.insert(0, {str(SRC)!r}); from library.apart import Index; Index({str(made.place)!r}, {str(made.library)!r}).update(lambda state: print(state["stage"], flush=True))'
    program = subprocess.Popen([sys.executable, '-B', '-c', code], stdout=subprocess.PIPE, text=True)
    assert [program.stdout.readline().strip() for _ in range(2)] == ['look', 'read']
    with pytest.raises(Busy):
        made.update()
    program.kill()
    program.wait()
    program.stdout.close()
    limit = time.monotonic() + 20
    while time.monotonic() < limit:
        try:
            assert made.update(stop=lambda: True).stopped
            return
        except Busy:
            time.sleep(0.2)
    raise AssertionError('the update goes on after its program')


def test_killed_among_the_small_files_it_leaves_no_trace(made):
    for n in range(60):
        tinypdf.write(made.library / f'more/{n}.pdf', [f'Polarisation, page number{n}.'])
    code = f'import sys; sys.path.insert(0, {str(SRC)!r}); from library.apart import Index; Index({str(made.place)!r}, {str(made.library)!r}).update(lambda state: print(state["done"], flush=True))'
    program = subprocess.Popen([sys.executable, '-B', '-c', code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    while program.stdout.readline().strip() != '5':
        pass
    program.kill()
    assert program.stderr.read() == ''                              # read to its end: both processes are over
    program.stdout.close()
    program.stderr.close()
    program.wait()
    assert 5 <= made.search('polarisation').total < 66 and made.update().added > 0 and made.search('polarisation').total == 66


def test_the_terminal_follows_the_settings_of_the_application(made, tmp_path):
    Settings(made.place, tmp_path / 'nowhere').change(library=made.library, left_out=['Top_1'])
    run = subprocess.run([sys.executable, '-B', '-m', 'library', 'update'], capture_output=True, text=True,
                         env=os.environ | {'PYTHONPATH': str(SRC), 'BIB_PRIVATE': str(made.place), 'BIB_LIBRARY': '/nowhere'})
    assert 'Report(added=3' in run.stdout and made.search('').total == 3, run
