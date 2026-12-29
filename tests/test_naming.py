"""The name of the library: who has it, what a PDF and its former name say together, and what is left to the user."""
import pytest

from library import naming
import tinypdf

TITLE = 'Quiet lines for slow rivers: a made-up study'
DATA = {'title': TITLE, 'subject': '2023 Conference;10.1109/OECC00000.2023.10000001'}


@pytest.mark.parametrize('name, does', [
    ('(2018, Zhang, ACP) Title.pdf', True), ('(s.d., s.a., s.i.) Title.pdf', True), ('(2023-06, Bly, JLT) A month after the year.pdf', True), ('(2016, de Vries, Pour la Science) Title.pdf', True),
    ('(2016, La Rivie\u0300re, Kestrel) Accents apart.pdf', True),
    ('(Bexfield, 2004) A treatise.pdf', False), ('(2018, Zhang) Title.pdf', False), ('(2018, , ACP) Title.pdf', False), ('(2018, Zhang, ACP).pdf', False), ('Title.pdf', False), ('(Zhang, 2018, ACP) Title.pdf', False)])
def test_who_has_it(name, does):
    assert naming.follows(name) is does


def test_nobody_knows():
    name = naming.file_name({'year': '', 'author': None, 'venue': ' ', 'title': 'Notes: rivers'})
    assert name == '(s.d., s.a., s.i.) Notes - rivers.pdf' and naming.follows(name)
    assert naming.file_name({'year': 2001, 'author': 'Bly, (Ann)', 'venue': 'A/B', 'title': 'x\ny'}) == '(2001, Bly Ann, A-B) x y.pdf', 'a comma or a bracket would cut the name elsewhere'


@pytest.mark.parametrize('name, year, author, venue, title', [
    ('(Bly, JLT 2021) Quiet lines.pdf', 2021, 'Bly', 'JLT', 'Quiet lines'),
    ('(Bly, OECC 22) Quiet lines.pdf', 2022, 'Bly', 'OECC', 'Quiet lines'),
    ('10-13 (Riverside, Bly, 2010 ) Quiet lines.pdf', 2010, '', '', 'Quiet lines, p. 10-13'),
    ('Quiet lines of the rivers JLT09.pdf', 2009, '', 'JLT', None),
])
def test_what_a_former_name_says(name, year, author, venue, title):
    said = naming.said(f'Folder/{name}')
    assert (said['year'], said['author'], said['venue']) == (year, author, venue) and title in (None, said['title'])


def paper(folder, name, *lines, **more):
    return tinypdf.write(folder / name, ['\n'.join(lines)], **{**DATA, **more})


def test_the_pdf_alone(tmp_path):
    row = naming.propose(paper(tmp_path, 'download.pdf', TITLE, 'Mira Oldenbrook1, Tomas Reval2', 'University of Nowhere'), 'download.pdf')
    assert (row['state'], naming.file_name(row)) == ('sure', '(2023, Oldenbrook, OECC) Quiet lines for slow rivers - a made-up study.pdf')


def test_the_former_name_settles_a_doubt(tmp_path):
    lines = TITLE, 'Zhang Mirabel', 'Somewhere'
    assert naming.propose(paper(tmp_path, 'a.pdf', *lines), 'a.pdf')['why'] == 'family name first?'
    row = naming.propose(paper(tmp_path, 'b.pdf', *lines), '(Zhang, 2023) Quiet lines for slow rivers.pdf')
    assert (row['author'], 'family name first?' in row['why']) == ('Zhang', False)


def test_the_former_name_says_otherwise(tmp_path):
    row = naming.propose(paper(tmp_path, 'a.pdf', TITLE, 'Mira Oldenbrook'), '(2003, Reval, JLT) Quiet lines for slow rivers.pdf')
    assert row['state'] == 'check' and {'author', 'year', 'venue'} <= set(row['why'].split(', '))


def test_the_author_of_a_bracket_is_the_one_printed(tmp_path):
    row = naming.propose(paper(tmp_path, 'a.pdf', 'Quiet lines', 'A page by Ann Bly', title=None, subject=None), '10-13 (Riverside, Bly, 2010 ) Quiet lines of rivers.pdf')
    assert (row['year'], row['author'], row['venue']) == (2010, 'Bly', 'Riverside') and row['state'] == 'check', 'this venue is in no table'


def test_a_scan_keeps_its_words(tmp_path):
    row = naming.propose(tinypdf.write(tmp_path / 'scan.pdf', [None]), 'Folder/Lectures on series.pdf')
    assert row['state'] == 'check' and naming.file_name(row) == '(s.d., s.a., s.i.) Lectures on series.pdf'


def words(*lines):
    """[(x, y, x, y, word)] of lines (height, top, text)."""
    return [(60 + 40 * n, top, 95 + 40 * n, top + height, word) for height, top, text in lines for n, word in enumerate(text.split())]


def test_the_largest_letters_make_the_title():
    page = words((9, 40, 'Optics Letters vol 3'), (20, 80, 'Quiet lines for'), (20, 104, 'slow rivers'), (11, 140, 'Mira Oldenbrook and Ann Bly'), (10, 700, 'The end of the page'))
    assert naming.largest(page) == 'Quiet lines for slow rivers'
    assert naming.largest(words((24, 30, 'Journal of Lightwave Technology'), (18, 80, 'Quiet lines for slow rivers'), (10, 700, 'The end of it'))) == 'Quiet lines for slow rivers', 'not the name of the journal'
    assert naming.largest([]) == ''


def test_junior_is_no_family_name():
    assert naming.family('Tomas Reval Jr.') == 'Reval' and naming.family('Jan de Vries') == 'de Vries' and naming.family('Ann Dal Reval') == 'Dal Reval'
