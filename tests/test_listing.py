"""The list of the whole library, and a disk set beside it: what is listed, what is read again, what is said of each file. On small folders made here."""
import errno
import hashlib
import json
import os
from pathlib import Path
import threading

import pytest

from interface import listings, places
from library import listing

TITLE = '(2001, Tarn, JLT) A title that is long enough.pdf'


def put(place, **files):
    for name, text in files.items():
        file = place / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    return place


@pytest.fixture
def library(tmp_path):
    return put(tmp_path / 'library', **{'A/one.pdf': 'one', f'A/{TITLE}': 'two', 'B/deep/three.mp4': 'three' * 9, 'B/empty.txt': '', '.hidden/x.pdf': 'x', 'B/Thumbs.db': 'x', 'B/~$draft.docx': 'x'})


@pytest.fixture
def disk(tmp_path):
    return put(tmp_path / 'disk', **{'there/uno.pdf': 'one', 'there/more/three.mp4': 'three' * 9, f'mixed/{TITLE}': 'two, with notes', 'mixed/uno again.pdf': 'one', 'mixed/none.txt': '',
                                     'new/first.pdf': 'new', 'new/second.pdf': 'new', 'new/z/third.pdf': 'another'})


def facts(place):
    return {p: (p.lstat().st_size, p.lstat().st_mtime_ns, p.lstat().st_ino) for p in place.rglob('*')}


def test_every_file_its_tree_and_its_content(library):
    (library / 'A/link.pdf').symlink_to(library / 'A/one.pdf')
    (library / 'nothing inside').mkdir()
    before = facts(library)
    made = listing.make(library)
    assert [f['path'] for f in made['list']] == [f'A/{TITLE}', 'A/one.pdf', 'B/empty.txt', 'B/deep/three.mp4'], 'hidden files, those of a system and links are left aside'
    assert {f['path']: f['sha256'] for f in made['list']} == {f['path']: hashlib.sha256((library / f['path']).read_bytes()).hexdigest() for f in made['list']}
    assert (made['files'], made['size'], made['folder'], made['closed']) == (4, 51, str(library), [])
    assert made['folders'] == [{'path': '', 'files': 4, 'size': 51}, {'path': 'A', 'files': 2, 'size': 6}, {'path': 'B', 'files': 2, 'size': 45}, {'path': 'B/deep', 'files': 1, 'size': 45},
                               {'path': 'nothing inside', 'files': 0, 'size': 0}]
    assert facts(library) == before, 'only read'


def test_what_is_written_can_be_read_by_a_person_and_by_a_program(library, tmp_path):
    made = listing.make(library)
    lines = listing.tree(made).splitlines()
    assert lines[0].startswith(f'{library}: 4 files, 4 folders, 51 B. ')
    assert lines[1:] == ['A/  2 files, 6 B', f'    {TITLE}  3 B', '    one.pdf  3 B', 'B/  2 files, 45 B', '    empty.txt  0 B', '    deep/  1 file, 45 B', '        three.mp4  45 B']
    text = listing.packed(made)
    assert json.loads(text) == made and sum(line.startswith('{"path": ') and '"sha256"' in line for line in text.splitlines()) == 4, 'one file a line'
    listing.write(text, tmp_path / 'list.json')
    assert listing.kept(tmp_path / 'list.json') == made
    with pytest.raises(FileExistsError):
        listing.write('other', tmp_path / 'list.json')
    listing.write('{"schema": "other"}', tmp_path / 'list.json', over=True)
    assert listing.kept(tmp_path / 'list.json') is None and listing.kept(tmp_path / 'nowhere.json') is None
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith('.')] == [], 'nothing is left beside'


def test_a_name_that_is_no_text(library, tmp_path):
    try:
        (library / 'A' / os.fsdecode(b'caf\xe9.pdf')).write_text('q')
    except OSError:
        pytest.skip('this disk takes no such name')
    made = listing.make(library)
    listing.write(listing.packed(made), tmp_path / 'list.json')
    listing.write(listing.tree(made), tmp_path / 'list.txt')
    assert listing.kept(tmp_path / 'list.json') == made and b'caf\xe9.pdf' in (tmp_path / 'list.txt').read_bytes()


def test_only_what_has_changed_is_read_again(library, monkeypatch):
    first, read = listing.make(library), []
    real = listing._sums
    monkeypatch.setattr(listing, '_sums', lambda root, files, *more: read.append([path for path, _ in files]) or real(root, files, *more))
    assert listing.make(library, None, first)['list'] == first['list'] and read.pop() == []
    (library / 'A/one.pdf').write_text('ONE')                        # the same size, another date
    put(library, **{'C/four.pdf': 'four'})
    again = listing.make(library, None, first)
    assert sorted(read.pop()) == ['A/one.pdf', 'C/four.pdf']
    assert next(f for f in again['list'] if f['path'] == 'A/one.pdf')['sha256'] == hashlib.sha256(b'ONE').hexdigest()
    listing.make(library / 'B', None, first)
    assert read.pop() == [], 'a folder of it is known too'


def test_a_file_that_cannot_be_read_is_said(library, monkeypatch):
    real = open

    def shut(path, *given, **more):
        if str(path).endswith('one.pdf'):
            raise PermissionError(errno.EACCES, 'Permission denied', str(path))
        return real(path, *given, **more)
    monkeypatch.setattr(listing, 'open', shut, raising=False)
    made = listing.make(library)
    (bad,) = [f for f in made['list'] if 'sha256' not in f]
    assert (bad['path'], bad['why']) == ('A/one.pdf', 'Permission denied') and made['files'] == 4
    monkeypatch.undo()
    assert all('sha256' in f for f in listing.make(library, None, made)['list']), 'read the next time'


def test_what_a_disk_holds_beside_the_library(library, disk):
    before = facts(disk)
    told = listing.compare(listing.make(library), disk)
    assert {f['path']: (f['state'], f.get('at')) for f in told['list']} == {
        'there/uno.pdf': ('same', 'A/one.pdf'), 'there/more/three.mp4': ('same', 'B/deep/three.mp4'), 'mixed/uno again.pdf': ('same', 'A/one.pdf'), f'mixed/{TITLE}': ('name', f'A/{TITLE}'),
        'mixed/none.txt': ('empty', None), 'new/first.pdf': ('new', None), 'new/second.pdf': ('twice', 'new/first.pdf'), 'new/z/third.pdf': ('new', None)}
    assert {state: (c['files'], c['size']) for state, c in told['counts'].items()} == {'same': (3, 51), 'twice': (1, 3), 'name': (1, 15), 'new': (2, 10), 'empty': (1, 0), 'unread': (0, 0)}
    assert facts(disk) == before, 'only read'


def test_a_folder_that_says_one_thing_is_one_line(library, disk):
    lines = listing.compare(listing.make(library), disk)['folders']
    assert [(d['path'], d['own'], d['there'], d['look'], d['new'], d['size']) for d in lines] == [('mixed', False, 2, 1, 0, 15), ('new', True, 1, 0, 1, 3), ('new/z', False, 0, 0, 1, 7), ('there', False, 2, 0, 0, 0)]
    text = listing.told(listing.compare(listing.make(library), disk))
    assert 'New: 2\n    new/first.pdf\n    new/z/third.pdf\n' in text and f'mixed/{TITLE}  =  A/{TITLE}' in text


def test_only_what_may_be_a_copy_is_read_on_the_disk(library, disk, monkeypatch):
    made, read, real = listing.make(library), [], listing._sums
    monkeypatch.setattr(listing, '_sums', lambda root, files, told, stop, readers: read.append((sorted(path for path, _ in files), readers)) or real(root, files, told, stop, readers))
    listing.compare(made, disk)
    assert read == [(['mixed/uno again.pdf', 'new/first.pdf', 'new/second.pdf', 'there/more/three.mp4', 'there/uno.pdf'], 1)], 'the others have a size that nothing has; one at a time'


def test_a_disk_that_is_the_library_or_is_not_there(library, tmp_path):
    made = listing.make(library)
    for disk, why in ((library / 'A', 'one is inside the other'), (tmp_path, 'one is inside the other'), (tmp_path / 'away', 'is not there')):
        with pytest.raises(listing.Missing, match=why):
            listing.compare(made, disk)
    (tmp_path / 'bare').mkdir()
    with pytest.raises(listing.Missing, match='holds no file'):
        listing.compare(made, tmp_path / 'bare')


def test_the_folder_that_holds_the_library(tmp_path, monkeypatch, library):
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    a, b = library / 'A', library / 'B'
    assert listing.whole([a, b]) == (library, [library]) and listing.whole([a]) == (a, [a])
    other = put(tmp_path / 'Papers', **{'late.pdf': 'late'})
    root, parts = listing.whole([a, other])
    assert (root, parts) == (tmp_path, [a, other]), 'never the whole home folder'
    made = listing.make(root, parts)
    assert [f['path'] for f in made['list']] == [f'library/A/{TITLE}', 'library/A/one.pdf', 'Papers/late.pdf']
    assert [d['path'] for d in made['folders']] == ['', 'library', 'library/A', 'Papers']
    with pytest.raises(listing.Missing, match='gone is not there'):
        listing.make(root, [a, tmp_path / 'gone'])


def test_a_stop_ends_it_where_it_is(library):
    stop = threading.Event()
    with pytest.raises(listing.Stopped):
        listing.make(library, None, None, lambda stage, done, total: stop.set() if stage == 'read' and done else None, stop.is_set)


# ---- for the page and for the terminal

@pytest.fixture
def lists(tmp_path, library, monkeypatch):
    monkeypatch.setenv('BIB_DOWNLOADS', str(tmp_path / 'Downloads/Papers'))
    (tmp_path / 'Downloads').mkdir()
    return listings.Listings(tmp_path / 'private', lambda: [library])


def ended(lists):
    lists.thread.join(20)
    assert not lists.now['running']
    return lists.now


def test_a_list_in_the_downloads_and_one_kept(lists, library, tmp_path):
    assert lists.told()['folder'] == str(library) and lists.told()['to'] == str(places.exports()) == str(tmp_path / 'Downloads')
    lists.begin('export')
    now = ended(lists)
    assert now['error'] is None and (now['report']['files'], now['report']['folders'], now['report']['unread']) == (4, 4, 0)
    written = [Path(p) for p in now['report']['written']]
    assert sorted(tmp_path.joinpath('Downloads').iterdir()) == sorted(written) and [p.suffix for p in written] == ['.json', '.txt']
    assert listing.kept(written[0]) == listing.kept(tmp_path / 'private/list.json')


def test_the_list_of_another_folder_does_not_take_its_place(lists, library, tmp_path, disk):
    lists.begin('export')
    ended(lists)
    kept = listing.kept(tmp_path / 'private/list.json')
    lists.export(library / 'A', lambda *told: None, tmp_path)
    assert listing.kept(tmp_path / 'private/list.json') == kept and listing.kept(next(tmp_path.glob('library-*.json')))['files'] == 2
    lists.begin('compare', disk=disk)
    assert ended(lists)['report']['counts']['same']['files'] == 3, 'beside the whole library'


def test_a_comparison_then_its_files(lists, library, disk, tmp_path):
    with pytest.raises(listings.Refused):
        lists.save()
    lists.begin('compare', disk=disk)
    assert ended(lists)['report']['counts']['new']['files'] == 2
    put(library, **{'C/first.pdf': 'new'})
    lists.begin('compare', disk=disk)
    assert ended(lists)['report']['counts']['new']['files'] == 1, 'what came since is known'
    text, packed = map(Path, lists.save())
    assert 'New: 1\n    new/z/third.pdf\n' in text.read_text() and json.loads(packed.read_text())['counts'] == lists.now['report']['counts'] and text.parent == tmp_path / 'Downloads'


def test_any_two_folders_either_way(lists, library, disk, tmp_path, monkeypatch):
    lists.begin('export')
    ended(lists)
    kept, read, real = listing.kept(tmp_path / 'private/list.json'), [], listing._sums
    monkeypatch.setattr(listing, '_sums', lambda root, files, told, stop, readers: read.append((root.name, sorted(path for path, _ in files), readers)) or real(root, files, told, stop, readers))
    other = put(tmp_path / 'other', **{'x/the same.pdf': 'another', 'x/alone.bin': 'nothing has this size' * 3, 'x/three.mp4': 'three' * 9})
    lists.begin('compare', disk, other)
    now = ended(lists)
    assert now['error'] is None and (now['report']['disk'], now['report']['folder']) == (str(other), str(disk)) and now['report']['counts']['same']['files'] == 2 and now['report']['counts']['new']['files'] == 1
    assert read[0] == ('disk', ['new/z/third.pdf', 'there/more/three.mp4'], 1), 'of a folder which is not the library, only what may be a copy'
    lists.begin('compare', other, disk)
    assert ended(lists)['report']['counts']['same']['files'] == 2
    lists.begin('compare', library / 'A', library / 'B')
    assert ended(lists)['report']['counts']['new']['files'] == 1, 'two folders of the library too'
    assert listing.kept(tmp_path / 'private/list.json') == kept, 'the list of the library is not touched'


def test_what_cannot_be_done_is_said(lists, library, tmp_path, monkeypatch):
    monkeypatch.setenv('BIB_DOWNLOADS', '/nowhere/Papers')
    lists.begin('export')
    assert ended(lists)['error'] == '/nowhere cannot be written (No such file or directory)'
    lists.begin('compare', disk=library / 'A')
    assert 'one is inside the other' in ended(lists)['error']
    lists.folders = lambda: []
    lists.begin('export')
    assert ended(lists)['error'] == 'No folder is chosen in the application'


def test_one_at_a_time_and_a_stop(lists, monkeypatch):
    held = threading.Event()
    real = listing.make

    def slow(*given):
        held.wait(20)
        return real(*given)
    monkeypatch.setattr(listing, 'make', slow)
    lists.begin('export')
    with pytest.raises(listings.Refused):
        lists.begin('export')
    lists.halt()
    held.set()
    assert ended(lists)['report'] is None and lists.now['error'] is None and lists.written == []
