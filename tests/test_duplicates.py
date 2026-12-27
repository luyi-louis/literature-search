"""The documents that are there more than once: one file in several places, two files of one paper; what the user leaves as it is."""
import shutil

import pytest

from interface.settings import Settings
from library import duplicates
from library.index import Index
import tinypdf


def words(*about):
    """A text long enough to be compared: a hundred words and more, no two lines alike."""
    return ' '.join(f'{a} {b}' for a in about for b in 'river mountain garden window letter morning candle shadow'.split())


TEXT = words(*'quincunx prism lantern quarter glass beam number loss'.split())
OTHER = words(*'zoetrope thulium photon line filter layer end count'.split())
LATER = f'{TEXT[:len(TEXT) // 2]} {OTHER}'                      # what an article keeps of the talk before it: a fifth
LONG_TITLE = 'Turning the beam of a lantern with prisms'


def page(text, own=''):
    return '\n'.join([own] * bool(own) + [' '.join(text.split()[i:i + 12]) for i in range(0, len(text.split()), 12)])


@pytest.fixture
def made(tmp_path):
    library = tmp_path / 'library'

    def put(name, *pages, **more):
        return tinypdf.write(library / name, list(pages), **more)
    index = Index(tmp_path / 'private', library)
    index.put, index.lib = put, library
    put('Top/(2001, Aldermoor, JLT) Something else entirely.pdf', page('One lonely page about nothing that the others hold .'))
    return index


def copied(index, name, to):
    (index.lib / to).parent.mkdir(parents=True, exist_ok=True)
    return shutil.copyfile(index.lib / name, index.lib / to)


def names(told):
    return [[d['path'].split('/')[-1] for d in g['documents']] for g in told['groups']]


def test_one_file_in_three_places(made):
    file = made.put('Top/(2018, Tarn, OE) Prisms.pdf', page(TEXT))
    copied(made, 'Top/(2018, Tarn, OE) Prisms.pdf', 'Thesis/prisms.pdf')
    copied(made, 'Top/(2018, Tarn, OE) Prisms.pdf', 'Else/Deep/prisms (2).pdf')
    made.update()
    told = made.duplicates()
    size = file.stat().st_size
    (group,) = told['groups']
    (d,) = group['documents']
    assert (told['total'], told['files'], told['free'], told['counts']) == (1, 2, 2 * size, {'file': 1, 'paper': 0, 'kept': 0})
    assert group['kinds'] == ['file'] and group['mark'] == f"{d['id']}*3" and d['tie'] is None and d['places'][0] == 'Top/(2018, Tarn, OE) Prisms.pdf'
    assert [made.file(d['id'], p) for p in d['places']] == [made.lib / p for p in d['places']], 'each place can be shown in its folder'
    assert made.file(d['id'], 'Top/none.pdf') is made.file(d['id'], str(made.lib / d['places'][0])) is None, 'and nothing but its places'
    assert made.overview()['spare'] == 2


def test_two_files_of_one_paper_by_their_text(made):
    made.put('Top/(2018, Tarn, OE) Prisms.pdf', page(TEXT))
    made.put('Top/download.pdf', page(TEXT + ' downloaded yesterday'))
    made.update()
    (group,) = made.duplicates()['groups']
    first, second = group['documents']
    assert first['title'] == 'Prisms', 'the one whose name says most is the one the others are compared with'
    assert group['kinds'] == ['paper'] and second['tie']['to'] == 0 and 0.5 <= second['tie']['text'] <= 1 and not second['tie']['doi']
    assert group['free'] == min(first['size'], second['size'])


def test_one_doi(made):
    made.put('Top/a.pdf', f'Prisms\ndoi: 10.1000/made.up.7\n{page(TEXT)}')
    made.put('Top/b.pdf', f'Prisms again\ndoi: 10.1000/MADE.up.7\n{page(OTHER)}')
    made.update()
    (group,) = made.duplicates()['groups']
    assert group['documents'][1]['tie']['doi'] is True and group['documents'][1]['tie']['text'] < 0.5


@pytest.mark.parametrize('one, other, same', [
    ('(2018, Tarn, OE) {}', '(2019, Tarn, JLT) {}', True),            # the talk, then the article
    ('(2018, Tarn, OE) {}', '(2024, Tarn, JLT) {}', False),
    ('(2018, Tarn, OE) {}', '(2018, Everleigh, JLT) {}', False),
    ('(2018, Tarn, OE) {}', '{}', False),                             # both have a text, and nobody says whose the second is
])
def test_one_title(made, one, other, same):
    made.put(f'Top/{one.format(LONG_TITLE)}.pdf', page(TEXT))
    made.put(f'Else/{other.format(LONG_TITLE)}.pdf', page(LATER))
    made.update()
    told = made.duplicates()
    assert told['total'] == same
    if same:
        tie = told['groups'][0]['documents'][1]['tie']
        assert tie | {'text': 0} == {'to': 0, 'doi': False, 'text': 0, 'title': True} and duplicates.SOME <= tie['text'] < duplicates.SAME


@pytest.mark.parametrize('title, same', [(LONG_TITLE, True), ('Lecture notes', False)])
def test_a_scan_has_only_its_title(made, title, same):
    made.put(f'Top/(2018, Tarn, OE) {title}.pdf', page(TEXT))
    made.put(f'Else/{title}.pdf', None, None)
    made.update()
    told = made.duplicates()
    assert told['total'] == same
    if same:
        assert [d['state'] for d in told['groups'][0]['documents']] == ['ok', 'no_text'], 'the one with a text first'
        assert told['groups'][0]['documents'][1]['tie']['text'] is None


def test_a_title_of_many_says_nothing(made):
    for n in range(duplicates.MOST + 1):
        made.put(f'Notes/{n}/(2018, Tarn, OE) {LONG_TITLE}.pdf', f'Number {n} of a series: {"abcdefghij"[n % 10] * 7} {n * 7919}')
    made.update()
    assert made.duplicates()['total'] == 0


def test_three_files_tied_one_to_the_next(made):
    """The third says the same as the second only: it is told so."""
    made.put(f'Top/(2018, Tarn, OE) {LONG_TITLE}.pdf', page(TEXT))
    made.put(f'Top/(2019, Tarn, JLT) {LONG_TITLE}.pdf', page(LATER))
    made.put('Top/x.pdf', page(LATER + ' downloaded yesterday'))
    made.update()
    (group,) = made.duplicates()['groups']
    ties = {d['path'].split('/')[-1]: d['tie'] for d in group['documents']}
    where = [d['path'].split('/')[-1] for d in group['documents']]
    assert len(ties) == 3 and ties['x.pdf']['text'] >= 0.5 and where[ties['x.pdf']['to']].startswith('(2019')


def test_kept_as_they_are_until_one_more_comes(made):
    made.put('Top/(2018, Tarn, OE) Prisms.pdf', page(TEXT))
    copied(made, 'Top/(2018, Tarn, OE) Prisms.pdf', 'Thesis/prisms.pdf')
    made.update()
    mark = made.duplicates()['groups'][0]['mark']
    kept = made.duplicates(kept=[mark])
    assert kept['total'] == 0 and kept['counts'] == {'file': 0, 'paper': 0, 'kept': 1} and made.duplicates(kept=[mark], which='kept')['groups'][0]['mark'] == mark
    copied(made, 'Top/(2018, Tarn, OE) Prisms.pdf', 'Else/prisms.pdf')
    made.update()
    assert made.duplicates(kept=[mark])['counts'] == {'file': 1, 'paper': 0, 'kept': 0}, 'one copy more: told again'
    for name in ('Thesis/prisms.pdf', 'Else/prisms.pdf'):
        (made.lib / name).unlink()
    made.put('Top/other.pdf', page(TEXT + ' downloaded yesterday'))
    made.update()
    assert made.duplicates(kept=[mark])['counts'] == {'file': 0, 'paper': 1, 'kept': 0}, 'another file of the paper: told'
    assert made.duplicates(kept=['nonsense', '', mark + ' x'])['counts']['paper'] == 1, 'what is no mark is left aside'


def test_the_words_and_the_kinds_filter(made):
    made.put('Top/(2018, Tarn, OE) Prisms.pdf', page(TEXT))
    made.put('Top/b.pdf', page(TEXT + ' downloaded yesterday'))
    copied(made, 'Top/b.pdf', 'Else/b.pdf')
    made.put('Top/(2020, Kestrel, JLT) Thulium.pdf', page(OTHER))
    copied(made, 'Top/(2020, Kestrel, JLT) Thulium.pdf', 'Else/t.pdf')
    made.update()
    assert made.duplicates()['counts'] == {'file': 2, 'paper': 1, 'kept': 0}, 'a group may be of both kinds'
    assert names(made.duplicates('thulium')) == [['(2020, Kestrel, JLT) Thulium.pdf']] and made.duplicates('year:2018')['total'] == 1
    assert made.duplicates(which='paper')['total'] == 1 and made.duplicates('thulium', which='paper') | {'groups': []} == {'total': 0, 'files': 0, 'free': 0, 'counts': {'file': 1, 'paper': 0, 'kept': 0}, 'groups': []}
    assert made.duplicates('nobody says this')['total'] == 0 and made.duplicates('-thulium')['total'] == 1
    with pytest.raises(ValueError):
        made.duplicates(which='all')


def test_a_copy_that_leaves_is_no_duplicate(made):
    made.put('Top/(2018, Tarn, OE) Prisms.pdf', page(TEXT))
    copy = copied(made, 'Top/(2018, Tarn, OE) Prisms.pdf', 'Thesis/prisms.pdf')
    other = made.put('Top/b.pdf', page(TEXT + ' downloaded yesterday'))
    made.update()
    assert made.duplicates()['files'] == 2
    copy.unlink()
    made.update()
    assert made.duplicates()['files'] == 1
    other.unlink()
    made.update()
    assert made.duplicates() == {'total': 0, 'files': 0, 'free': 0, 'counts': {'file': 0, 'paper': 0, 'kept': 0}, 'groups': []}


def test_a_link_is_no_copy(made):
    """The file it leads to would be the only one: nothing may be deleted because of it."""
    file = made.put('Top/(2018, Tarn, OE) Prisms.pdf', page(TEXT))
    (made.lib / 'Links').mkdir()
    (made.lib / 'Links/a.pdf').symlink_to(file)
    (made.lib / 'Links/b.pdf').hardlink_to(file)
    made.update()
    assert made.duplicates()['total'] == 0 == made.overview()['spare'] and made.overview()['several'] == 1
    copied(made, 'Top/(2018, Tarn, OE) Prisms.pdf', 'Else/a.pdf')
    made.update()
    (group,) = made.duplicates()['groups']
    assert (group['files'], group['free']) == (1, file.stat().st_size) and 'Links/a.pdf' not in group['documents'][0]['places'] and len(group['documents'][0]['places']) == 2


def test_only_what_is_there_now_counts(made, tmp_path):
    """A copy just deleted, a disk that is away: what is left may be the only one at hand."""
    made.put('Top/(2018, Tarn, OE) Prisms.pdf', page(TEXT))
    made.put('Top/b.pdf', page(TEXT + ' downloaded yesterday'))
    disk = tmp_path / 'disk'
    disk.mkdir()
    shutil.copyfile(made.lib / 'Top/b.pdf', disk / 'b.pdf')
    made.others = [disk]
    made.update()
    assert made.duplicates()['files'] == 2
    disk.rename(tmp_path / 'away')
    told = made.duplicates()
    assert told['files'] == 1 and told['counts'] == {'file': 0, 'paper': 1, 'kept': 0}
    (made.lib / 'Top/b.pdf').unlink()
    assert made.duplicates()['total'] == 0, 'before any update'
    (tmp_path / 'away').rename(disk)
    assert made.duplicates()['counts'] == {'file': 0, 'paper': 1, 'kept': 0}


def test_the_name_of_a_journal_is_not_that_of_a_paper(made):
    journal = 'Journal of Lightwave Technology'
    made.put('Top/(2018, Tarn) Prisms.pdf', page(TEXT, journal), title=journal, author='Tarn')
    made.put('Top/(2019, Tarn) Thulium.pdf', page(OTHER, journal), title=journal, author='Tarn')
    made.update()
    assert made.duplicates()['total'] == 0


def test_a_better_name_that_comes_later_is_looked_at(made):
    """No document is new, one is better named: another file of its paper is told, until that name leaves."""
    made.put(f'Top/(2018, Tarn, OE) {LONG_TITLE}.pdf', None, None)
    made.put('Top/download.pdf', page(TEXT))
    made.update()
    assert made.duplicates()['total'] == 0
    copied(made, 'Top/download.pdf', f'Else/{LONG_TITLE}.pdf')
    made.update()
    assert made.duplicates()['counts'] == {'file': 1, 'paper': 1, 'kept': 0}
    made.left_out = ['Else']
    made.update()
    assert made.duplicates()['total'] == 0


def test_a_kept_group_is_what_is_left_of_it(made, tmp_path):
    file = 'Top/(2018, Tarn, OE) Prisms.pdf'
    made.put(file, page(TEXT))
    copy = copied(made, file, 'Thesis/prisms.pdf')
    made.update()
    kept = Settings(tmp_path / 'settings', None)
    kept.keep(made.duplicates()['groups'][0]['mark'], True)
    kept.trim(made.spread)
    assert made.duplicates(kept=kept.kept)['counts']['kept'] == 1
    copy.unlink()
    made.update()
    kept.trim(made.spread)
    assert kept.kept == []
    copied(made, file, 'Else/prisms.pdf')
    made.update()
    assert made.duplicates(kept=kept.kept)['counts'] == {'file': 1, 'paper': 0, 'kept': 0}, 'a copy that comes later is told'


def test_what_is_cut_of_a_mark():
    a, b = 'a' * 12, 'b' * 12
    assert duplicates.cut(f'{a}*3 {b}*1', {a: 2, b: 1}) == f'{a}*2 {b}*1' and duplicates.cut(f'{a}*3 {b}*1', {a: 5}) == f'{a}*3'
    assert duplicates.cut(f'{a}*2 {b}*1', {b: 1}) is None is duplicates.cut(f'{a}*2', {a: 1})


@pytest.mark.parametrize('one, other', [('Tarn', 'A. Tarn'), ('Tarn A.', 'Alice Tarn'), ('Tarn and Kestrel', 'Tarn')])
def test_one_first_author_however_written(one, other):
    row = dict(number=1, doi=None, sketch=None, title=LONG_TITLE, own_title=None, year=2018, state='ok')
    assert duplicates.pairs([tuple((row | {'number': n, 'authors': who})[k] for k in duplicates.KNOWN) for n, who in enumerate((one, other))]) and not duplicates.pairs(
        [tuple((row | {'number': n, 'authors': who})[k] for k in duplicates.KNOWN) for n, who in enumerate((one, 'Kestrel'))])


def test_an_index_of_before_looks_for_them_at_its_next_update(made):
    """The rules have changed since it was made: no document is read again."""
    made.put(f'Top/(2018, Tarn, OE) {LONG_TITLE}.pdf', page(TEXT))
    made.put(f'Else/{LONG_TITLE}.pdf', None, None)
    made.update()
    with made._reading() as db:
        assert db.execute('SELECT count(*) FROM twin').fetchone() == (2,)
    db, _ = made._open()
    db.execute('DELETE FROM twin')
    db.execute("DELETE FROM about WHERE name = 'duplicates'")
    db.close()
    assert made.duplicates()['total'] == 0
    report = made.update()
    assert (report.added, report.changed) == (0, 0) and made.duplicates()['total'] == 1


def test_nothing_of_the_groups_enters_the_documents(made):
    """The list of the documents is kept from one question to the next: the groups leave it as it was."""
    made.put('Top/a.pdf', page(TEXT))
    made.put('Top/b.pdf', page(TEXT + ' downloaded yesterday'))
    made.update()
    before = [d for d in made.search('').documents]
    made.duplicates()
    assert made.search('').documents == before


def test_without_an_index_there_is_none(tmp_path):
    assert Index(tmp_path / 'private', None).duplicates('x', kept=['a'])['total'] == 0


def test_a_group_kept_covers_what_is_less():
    a, b = 'a' * 12, 'b' * 12
    assert duplicates.covers(f'{a}*2 {b}*1', f'{a}*2') and duplicates.covers(f'{a}*3', f'{a}*2')
    assert not duplicates.covers(f'{a}*2', f'{a}*3') and not duplicates.covers(f'{a}*2', f'{a}*2 {b}*1')
