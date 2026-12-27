"""The trash of the computer: a file goes there whole and comes back; nothing is written over."""
import os
import pathlib
import re
import shutil
import subprocess
import urllib.parse

import pytest

from interface import trash

pytestmark = pytest.mark.skipif(not trash.HERE, reason='no trash known on this computer')


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'share'))
    return tmp_path / 'share/Trash'


def made(path, text='words'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_there_and_back(tmp_path, home):
    file = made(tmp_path / 'My papers/100% « été » #1.pdf')
    moved = trash.put(file)
    assert not file.exists() and pathlib.Path(moved.now) == home / 'files' / file.name and pathlib.Path(moved.now).read_text() == 'words'
    note = (home / 'info' / (file.name + '.trashinfo')).read_text('ascii')
    assert re.fullmatch(r'\[Trash Info\]\nPath=(.+)\nDeletionDate=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\n', note) and urllib.parse.unquote(note.split('\n')[1][5:]) == str(file)
    assert os.stat(home).st_mode & 0o777 == 0o700
    shutil.rmtree(file.parent)
    trash.back(moved)
    assert file.read_text() == 'words' and not any((home / 'files').iterdir()) and not any((home / 'info').iterdir())


@pytest.mark.skipif(not shutil.which('gio'), reason='no gio here to compare with')
def test_written_as_the_file_manager_writes_it(tmp_path, home):
    notes = []
    for put in (lambda f: subprocess.run(['gio', 'trash', str(f)], check=True), trash.put):
        put(made(tmp_path / "My papers/l'été, 100% (a+b) [c] {d} ~e;f=g&h@i:j!k$l*m.pdf"))
        (note,) = (home / 'info').iterdir()
        notes.append((note.name, [urllib.parse.unquote(line.split('=')[1]) if line.startswith('Path=') else line.partition('=')[0] for line in note.read_text().splitlines()]))
        shutil.rmtree(home)
    assert notes[0] == notes[1]


def test_the_same_name_again(tmp_path, home):
    moved = [trash.put(made(tmp_path / f'{n}/a.tar.pdf', str(n))) for n in range(3)]
    assert [pathlib.Path(m.now).name for m in moved] == ['a.tar.pdf', 'a.tar.2.pdf', 'a.tar.3.pdf'] and [pathlib.Path(m.now).read_text() for m in moved] == ['0', '1', '2']
    made(home / 'files/b.pdf', 'without its note')
    assert pathlib.Path(trash.put(made(tmp_path / 'b.pdf')).now).name == 'b.2.pdf' and (home / 'files/b.pdf').read_text() == 'without its note' and not (home / 'info/b.pdf.trashinfo').exists()
    long = made(tmp_path / ('é' * 125 + '.pdf'))
    moved = trash.put(long)
    assert not long.exists()
    trash.back(moved)
    assert long.exists()


def test_nothing_is_written_over_on_the_way_back(tmp_path, home):
    file = made(tmp_path / 'a.pdf')
    moved = trash.put(file)
    made(file, 'another')
    with pytest.raises(trash.NoTrash, match='Another file is in its place'):
        trash.back(moved)
    assert file.read_text() == 'another' and pathlib.Path(moved.now).exists()
    file.unlink()
    os.unlink(moved.now)
    with pytest.raises(trash.NoTrash, match='no longer in the trash'):
        trash.back(moved)


def test_a_link_goes_itself(tmp_path, home):
    file, link = made(tmp_path / 'a.pdf'), tmp_path / 'link.pdf'
    link.symlink_to(file)
    moved = trash.put(link)
    assert file.exists() and not os.path.lexists(link) and os.path.islink(moved.now)


def test_another_disk_has_its_own(tmp_path, home, monkeypatch):
    disk, real = tmp_path / 'disk', trash._device
    monkeypatch.setattr(trash, '_device', lambda path: 77 if pathlib.Path(path).is_relative_to(disk) else real(path))
    file = made(disk / 'Papers/été.pdf')
    (tmp_path / 'way').symlink_to(disk / 'Papers')
    moved = trash.put(tmp_path / 'way/été.pdf')             # by a link to one of its folders: the trash of the disk all the same
    own = disk / f'.Trash-{os.getuid()}'
    assert pathlib.Path(moved.now) == own / 'files/été.pdf' and (own / 'info/été.pdf.trashinfo').read_text().split('\n')[1] == 'Path=Papers/%C3%A9t%C3%A9.pdf' and not home.exists()
    trash.back(moved)
    assert file.exists()
    shared = disk / '.Trash'
    shared.mkdir()
    shared.chmod(0o1777)
    assert pathlib.Path(trash.put(file).now) == shared / str(os.getuid()) / 'files/été.pdf'


def test_a_trash_that_leads_elsewhere_is_not_taken(tmp_path, home):
    file = made(tmp_path / 'a.pdf')
    (tmp_path / 'elsewhere').mkdir()
    home.parent.mkdir()
    home.symlink_to(tmp_path / 'elsewhere')
    with pytest.raises(trash.NoTrash):
        trash.put(file)
    assert file.exists() and not any((tmp_path / 'elsewhere').iterdir())


def test_a_file_that_does_not_move_leaves_no_note(tmp_path, home, monkeypatch):
    file = made(tmp_path / 'a.pdf')

    def refused(*given):
        raise PermissionError(13, 'Permission denied')
    monkeypatch.setattr(os, 'rename', refused)
    with pytest.raises(trash.NoTrash, match='Permission denied'):
        trash.put(file)
    assert file.exists() and not any((home / 'info').iterdir())
