"""Several folders make the library: each is read where it is, one that is away loses nothing, one taken off the list leaves the index."""
import os
import shutil
import sqlite3

import pytest

from library.apart import Index as Apart
from library.index import Index, NoLibrary
from library.search import top
import tinypdf

TEXT = 'Polarisation of light in a long fibre, seen from its far end.\n'


def counts(report):
    return report.added, report.changed, report.removed, report.moved


def paths(index, query='', **more):
    return sorted(d['path'] for d in index.search(query, **more).documents)


@pytest.fixture
def three(tmp_path):
    tinypdf.write(tmp_path / 'main/Top/(2018, Zhang, ACP) Light in a fibre.pdf', [TEXT + 'Alpha words.'])
    tinypdf.write(tmp_path / 'main/loose.pdf', [TEXT + 'Bravo words.'])
    tinypdf.write(tmp_path / 'Zotero/storage/AB12/Bo et al. - 2020 - A thing seen.pdf', [TEXT + 'Charlie words.'])
    tinypdf.write(tmp_path / 'Zotero/delta.pdf', [TEXT + 'Delta words.'])
    tinypdf.write(tmp_path / 'papers/echo.pdf', [TEXT + 'Echo words.'])
    return Index(tmp_path / 'private', tmp_path / 'main', others=[tmp_path / 'Zotero', tmp_path / 'papers'])


def test_each_is_read_where_it_is(three, tmp_path):
    assert counts(three.update()) == (5, 0, 0, 0) and counts(three.update()) == (0, 0, 0, 0)
    zotero, papers = f'{tmp_path}/Zotero', f'{tmp_path}/papers'
    assert paths(three) == sorted(['Top/(2018, Zhang, ACP) Light in a fibre.pdf', 'loose.pdf', f'{zotero}//storage/AB12/Bo et al. - 2020 - A thing seen.pdf', f'{zotero}//delta.pdf', f'{papers}//echo.pdf'])
    (d,) = three.search('charlie').documents
    assert (d['authors'], d['year'], d['title'], d['folder']) == ('Bo', 2020, 'A thing seen', zotero)
    assert three.file(d['id']) == tmp_path / 'Zotero/storage/AB12/Bo et al. - 2020 - A thing seen.pdf'
    assert three.overview()['folders'] == [{'value': zotero, 'count': 2}, {'value': '', 'count': 1}, {'value': papers, 'count': 1}, {'value': 'Top', 'count': 1}]
    assert len(paths(three, folder=zotero)) == 2 and paths(three, folder=f'{zotero}//storage') == [d['path']] and paths(three, folder='') == ['loose.pdf']


def test_one_that_is_away_loses_nothing(three, tmp_path):
    three.update()
    for folder in ('Zotero', 'main'):
        away = (tmp_path / folder).rename(tmp_path / 'away')
        assert counts(three.update()) == (0, 0, 0, 0)
        (tmp_path / folder).mkdir()                     # the empty folder of a disk that is not mounted
        assert counts(three.update()) == (0, 0, 0, 0) and three.overview()['documents'] == 5
        (tmp_path / folder).rmdir()
        away.rename(tmp_path / folder)
    for folder in ('Zotero', 'main', 'papers'):
        (tmp_path / folder).rename(tmp_path / f'{folder} away')
    with pytest.raises(NoLibrary):
        three.update()
    assert three.overview()['documents'] == 5


def test_one_taken_off_the_list_leaves(three, tmp_path):
    three.update()
    assert three.leaving(three.folders()) == 0 and three.leaving(three.folders()[1:]) == 2 and three.leaving(three.folders()[:1]) == 3
    three.others = [tmp_path / 'papers']
    assert counts(three.update()) == (0, 0, 2, 0) and paths(three, 'charlie') == []


def test_the_first_taken_off_the_next_takes_its_place_without_being_read_again(three, tmp_path, monkeypatch):
    three.update()
    before = {d['id'] for d in three.search('light').documents}
    monkeypatch.setattr('library.pdf.read', None)
    three.library, three.others = tmp_path / 'Zotero', [tmp_path / 'papers']
    report = three.update()
    assert counts(report) == (0, 0, 2, 0) and paths(three, 'delta') == ['delta.pdf'] and {d['id'] for d in three.search('light').documents} < before


def test_the_first_taken_off_while_the_next_is_away(three, tmp_path):
    three.update()
    (tmp_path / 'Zotero').rename(tmp_path / 'away')
    three.library, three.others = tmp_path / 'Zotero', [tmp_path / 'papers']
    assert counts(three.update()) == (0, 0, 2, 0) and paths(three) == [f'{tmp_path}/papers//echo.pdf', 'delta.pdf', 'storage/AB12/Bo et al. - 2020 - A thing seen.pdf']
    (tmp_path / 'away').rename(tmp_path / 'Zotero')
    assert counts(three.update()) == (0, 0, 0, 0) and three.file(three.search('delta').documents[0]['id']) == tmp_path / 'Zotero/delta.pdf'


def test_the_first_becomes_another_and_the_other_the_first(three, tmp_path, monkeypatch):
    shutil.copy(tmp_path / 'papers/echo.pdf', tmp_path / 'Zotero/loose.pdf')           # one name in both
    three.update()
    monkeypatch.setattr('library.pdf.read', None)
    three.library, three.others = tmp_path / 'Zotero', [tmp_path / 'main', tmp_path / 'papers']
    assert counts(three.update()) == (0, 0, 0, 0) and paths(three, 'bravo') == [f'{tmp_path}/main//loose.pdf']
    assert three.search('echo').documents[0]['places'] == ['loose.pdf', f'{tmp_path}/papers//echo.pdf'] or len(three.search('echo').documents[0]['places']) == 2


def test_all_taken_off_all_leave(three, tmp_path):
    three.update()
    kept, (old,) = three.folders(), three.search('bravo').documents
    three.library, three.others = None, []
    with pytest.raises(NoLibrary):
        three.update()
    assert three.overview()['documents'] == 0 and three.document(old['id']) is None
    tinypdf.write(tmp_path / 'new/loose.pdf', [TEXT + 'Golf words.'])                    # the same name in another library is another document
    three.library = tmp_path / 'new'
    assert counts(three.update()) == (1, 0, 0, 0) and three.search('golf').documents[0]['id'] != old['id']
    three.library, three.others = kept[0], kept[1:]
    assert three.update().added == 5 and three.search('bravo').documents[0]['id'] == old['id']


def test_one_left_without_a_pdf_lets_the_other_leave(three, tmp_path):
    (tmp_path / 'bare').mkdir()
    (tmp_path / 'bare/notes.txt').write_text('x')
    three.others = []
    three.update()
    three.library = tmp_path / 'bare'
    with pytest.raises(NoLibrary):
        three.update()
    assert three.overview()['documents'] == 0


def test_an_index_of_before_whose_first_folder_was_not_kept(three, tmp_path):
    """Version 1.01.0 did not write which folder its paths begin at."""
    three.others = []
    three.update()
    with sqlite3.connect(three.place / 'index.sqlite3') as db:
        db.execute("DELETE FROM about WHERE name = 'first'")
    db.close()
    three.library, three.others = None, [tmp_path / 'papers']                            # nothing chosen yet, a PDF fetched
    assert counts(three.update()) == (1, 0, 0, 0) and three.overview()['documents'] == 3
    three.library = tmp_path / 'main'
    assert counts(three.update()) == (0, 0, 0, 0) and three.overview()['documents'] == 3


def test_the_folders_above_a_folder_say_nothing(three, tmp_path):
    tinypdf.write(tmp_path / 'jane/X_Thesis/Refs/hotel.pdf', [TEXT + 'Hotel words.'])
    three.others = [tmp_path / 'jane/X_Thesis/Refs']
    three.update()
    assert paths(three, 'jane') == [] and paths(three, tmp_path.name.split('_')[0] + ' hotel') == [] and three.search('hotel').documents[0]['kind'] == 'other' and len(paths(three, 'refs')) == 1


def test_the_folder_of_the_index_is_never_read(tmp_path):
    tinypdf.write(tmp_path / 'home/made/a.pdf', ['A kept thing'])
    tinypdf.write(tmp_path / 'home/Papers/b.pdf', ['Another thing'])
    index = Index(tmp_path / 'home/made', tmp_path / 'home')
    assert index.update().added == 1 and paths(index) == ['Papers/b.pdf']


def test_a_file_moved_from_one_to_another_keeps_its_identifier(three, tmp_path):
    three.update()
    (before,) = three.search('delta').documents
    shutil.move(tmp_path / 'Zotero/delta.pdf', tmp_path / 'main/Top/delta.pdf')
    assert counts(three.update()) == (0, 0, 0, 1)
    (after,) = three.search('delta').documents
    assert (after['id'], after['path']) == (before['id'], 'Top/delta.pdf')


def test_the_same_document_in_two_folders_is_one(three, tmp_path):
    shutil.copy(tmp_path / 'Zotero/delta.pdf', tmp_path / 'papers/delta.pdf')
    three.update()
    (d,) = three.search('delta').documents
    assert sorted(top(p) for p in d['places']) == [f'{tmp_path}/Zotero', f'{tmp_path}/papers'] and three.leaving([tmp_path / 'papers']) == 3


def test_no_folder_chosen(tmp_path):
    index = Index(tmp_path / 'private', None)
    with pytest.raises(NoLibrary):
        index.update()
    assert index.overview()['library'] == '' and index.search('light').total == 0


def test_a_link_between_two_folders_is_followed_and_one_out_of_them_is_not(three, tmp_path):
    tinypdf.write(tmp_path / 'elsewhere/foxtrot.pdf', [TEXT + 'Foxtrot words.'])
    (tmp_path / 'papers/link.pdf').symlink_to(tmp_path / 'Zotero/delta.pdf')
    (tmp_path / 'papers/out.pdf').symlink_to(tmp_path / 'elsewhere/foxtrot.pdf')
    three.update()
    assert len(three.search('delta').documents[0]['places']) == 2 and paths(three, 'foxtrot') == []


def test_in_a_process_of_its_own(three):
    apart = Apart(three.place, three.library, (), three.others)
    assert counts(apart.update()) == (5, 0, 0, 0) and len(paths(apart)) == 5


@pytest.mark.skipif(os.name == 'nt', reason='the paths of Linux')
def test_the_top_of_a_place():
    assert [top(p) for p in ('a.pdf', 'A/b/c.pdf', '/x/Zotero//a.pdf', '/x/Zotero//s/a.pdf', 'C:/x//a.pdf', '//server/share//s/a.pdf')] == ['', 'A', '/x/Zotero', '/x/Zotero', 'C:/x', '//server/share']


# ---------------------------------------------------------------- names that say nothing

def test_a_number_for_a_name_the_document_says_its_title(tmp_path):
    page = 'On the gain of a made-up amplifier\nAnne Martin and Paul Durand\n© 2016\ndoi: 10.1000/made.up'
    tinypdf.write(tmp_path / 'main/1-s2.0-S00304018203-main.pdf', [page, TEXT], title='On the gain of a made-up amplifier', author='Anne Martin and Paul Durand')
    tinypdf.write(tmp_path / 'main/Some notes on amplifiers.pdf', [page, TEXT, TEXT], title='On the gain of a made-up amplifier', author='Anne Martin')
    index = Index(tmp_path / 'private', tmp_path / 'main')
    index.update()
    shown = {d['path']: (d['title'], d['authors'], d['year'], d['kind']) for d in index.search('gain').documents}
    assert shown == {'1-s2.0-S00304018203-main.pdf': ('On the gain of a made-up amplifier', 'Martin', 2016, 'article'), 'Some notes on amplifiers.pdf': ('Some notes on amplifiers', None, None, 'article')}
