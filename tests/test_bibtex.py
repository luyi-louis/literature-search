"""The one form of a reference: bibtex.py, venues.py, header.py. Every reference here is made up."""
import pytest

from library import bibtex, header, venues

ROUGH = r'''
% @article{Commented2000, title = {not read}}
@string{jlt = "J. Light. Tech."}
@article{A-Martin2016,
  title = "Improving {PDL} tolerance of {M-QAM} at 100 {Gb}/s: a 4D Raman study",
  author = {Ann{\'e} B. Martin and Durand, P.Q. and van der Berg, Jan and M\"uller, K.},
  journal = jlt, volume = 18, number = {6}, pages = {61-74}, publisher = {IEEE}, month = jan, issn = {1},
  doi = {https://doi.org/10.1000/made.up_1}, year = {2016},
}
@inproceedings{B-Petit2020, title={On Things}, author={Petit, B.}, booktitle={The 46th European Conference on Optical Communications, 2020}, journal={x}, pages={Tu1A.2}, year=2020}
'''


def entries():
    return {key: bibtex.standard((kind, key, f)) for kind, key, f in bibtex.read(ROUGH)}


def test_a_rough_entry_in_the_one_form():
    (entry, notes) = entries()['A-Martin2016']
    assert bibtex.write(entry) == r'''@article{A-Martin2016,
    author       = {Martin, Anné B. and Durand, P. Q. and van der Berg, Jan and
                    Müller, K.},
    title        = {Improving {PDL} tolerance of {M-QAM} at 100 {Gb/s}: a {4D}
                    {Raman} study},
    journal      = {J. Lightwave Technol.},
    volume       = {18},
    number       = {6},
    pages        = {61--74},
    year         = {2016},
    doi          = {10.1000/made.up_1}
}
''' and notes == []


LAID = '''% CHAPTER 0

@article{B-Martin2017,
  title         = {A title that is much too long to hold in one line and that somebody cut
                   \there by hand, on {WDM}},
\tyear \t= 2017,
    author={Anne Martin and Benjamin Durand-Dupont and Charlotte de la Tour and {A Company With a Name That Is Longer Than One Whole Line of This File}},
    note = "said twice", url={https://example.org/LONG}
}
% between
@misc{twice, title={One}, year={2001}, title={Two}, year=2001}
% after
@misc{open, title={Never closed
'''.replace('LONG', 'long/' * 20)


def test_every_equal_sign_in_one_column_and_80_characters_at_most():
    text = bibtex.aligned(LAID)
    laid = text[:text.index('% after')]
    assert {line.index(' = {') for line in laid.splitlines() if ' = {' in line} == {16}
    assert [line for line in laid.splitlines() if len(line) > 80] == ['    url          = {https://example.org/' + 'long/' * 20 + '}']
    assert 'Durand-Dupont and\n' in laid
    assert laid.startswith('% CHAPTER 0\n\n@article{B-Martin2017,\n    title        = {A title that is much too long')
    assert bibtex.read(text) == bibtex.read(LAID) and bibtex.aligned(text) == text
    assert '@misc{twice,\n    title        = {One},\n    year         = {2001},\n    title        = {Two}\n}\n% after' in text           # said twice the same: once
    assert text[text.index('% after'):] == LAID[LAID.index('% after'):]                 # what is not understood is left as it was
    assert '% title there twice: Two\n@misc{twice,' in bibtex.whole(LAID)[0]


@pytest.mark.parametrize('long', range(40, 130))
def test_the_last_line_holds_its_brace_and_its_comma(long):
    title = ' '.join('abcde'[:1 + n % 5] for n in range(long))[:long].strip()
    for fields in ({'title': title}, {'title': title, 'year': '2000'}):
        text = bibtex.write(('misc', 'k', fields))
        assert max(map(len, text.splitlines())) <= 80 and bibtex.read(text)[0][2] == fields


def test_a_thin_space_is_kept_when_only_the_layout_changes():
    assert '265\u2009GHz at\u00a0last' in bibtex.aligned('@misc{a, title={At 265\u2009GHz \t at\u00a0last}}')


def test_a_conference_loses_its_number_and_its_year():
    (kind, _, f), notes = entries()['B-Petit2020']
    assert (kind, f['booktitle'], f['pages'], notes) == ('inproceedings', 'European Conference on Optical Communication', 'Tu1A.2', []) and 'journal' not in f


def test_the_form_written_is_read_again_the_same():
    for entry, _ in entries().values():
        assert bibtex.standard(bibtex.read(bibtex.write(entry))[0])[0] == entry


@pytest.mark.parametrize('kind, fields, note', [
    ('article', {'author': 'A. B', 'title': 'T', 'journal': 'JLT', 'year': '2000', 'pages': '1'}, 'volume missing'),
    ('article', {'author': 'A. B', 'title': 'T', 'journal': 'Gazette of Nowhere', 'volume': '1', 'year': '2000', 'pages': '1'}, 'journal not in the table: Gazette of Nowhere'),
    ('book', {'author': 'A. B', 'title': 'T', 'publisher': 'P', 'year': '2000', 'doi': 'tel-0123'}, 'not a DOI: tel-0123'),
    ('book', {'author': 'A. B', 'title': 'T', 'publisher': 'P', 'year': 'soon'}, 'year not understood: soon')])
def test_what_is_wrong_is_said(kind, fields, note):
    assert note in bibtex.standard((kind, 'x', fields))[1]


@pytest.mark.parametrize('typed, wanted', [
    ('Anne B. Martin', ['Martin, Anne B.']), ('Martin, A.B.', ['Martin, A. B.']), ('ANNE MARTIN and Paul Durand', ['Martin, Anne', 'Durand, Paul']),
    ('Ludwig van den Berg', ['van den Berg, Ludwig']), ('{Some Company}', ['{Some Company}']), ('OFS', ['OFS']), ('A. Martin and others', ['Martin, A.', 'others']),
    ('A. Martin et al.', ['Martin, A.', 'others']), ('Zoé Durand-\n Martin', ['Durand-Martin, Zoé']), ('Martin, Anne; Durand, Paul', ['Martin, Anne', 'Durand, Paul'])])
def test_names(typed, wanted):
    assert bibtex.people(typed) == wanted


@pytest.mark.parametrize('typed, wanted', [
    ('Long-Haul Links', 'Long-Haul Links'), ('PDM-QPSK at 100 GBd', '{PDM-QPSK} at 100 {GBd}'), ('An O-band study', 'An {O-band} study'), ('Kerr effect', '{Kerr} effect'),
    ('Kramers–Kronig receivers.', '{Kramers–Kronig} receivers'), ('{All Of It}', 'All Of It'), (r'Field $E_{xY}$ & more', r'Field $E_{xY}$ \& more'), ('ALL IN CAPITALS', 'ALL IN CAPITALS')])
def test_titles(typed, wanted):
    assert bibtex.title(typed) == wanted and bibtex.title(wanted) == wanted


def test_keys():
    f = {'author': 'da Silva, Anne-Marie and Durand, P.', 'title': 'On the CMA of Things', 'year': '2016'}
    assert bibtex.key(f) == 'AM-daSilva2016' and bibtex.key(f, {'AM-daSilva2016'}) == 'AM-daSilva2016-CMA'
    assert bibtex.key(f, {'AM-daSilva2016', 'AM-daSilva2016-CMA'}) == 'AM-daSilva2016-Things'
    assert bibtex.key({'author': 'Łukasz', 'year': '2001'}) == 'Lukasz2001' and bibtex.key({'title': 'the notes'}) == 'Notes' and bibtex.key({}) == 'Anonymous'


@pytest.mark.parametrize('typed, wanted', [
    ('JLT', 'J. Lightwave Technol.'), ('J. Light. Tech.', 'J. Lightwave Technol.'), ('Journal of Lightwave Technology', 'J. Lightwave Technol.'), ('PRL', 'Phys. Rev. Lett.'), ('PRL A', 'Phys. Rev. A'),
    ('Trans. Inf. Theory', 'IEEE Trans. Inf. Theory'), (r'AT\&T Technical Journal', 'AT&T Tech. J.'), ('nat.phot', 'Nat. Photonics'), ('nat', 'Nature'), ('Proceedings of the IEEE', 'Proc. IEEE'),
    ('OFC 2003 Optical Fiber Communications Conference, 2003.', 'Optical Fiber Communication Conference'), ('2016 18th International Conference on Transparent Optical Networks (ICTON)', 'International Conference on Transparent Optical Networks'),
    ('Proceedings of Internationnal Conference on Communications', 'IEEE International Conference on Communications'), ('ArXivs', 'arXiv')])
def test_venues(typed, wanted):
    assert venues.find(typed).short == wanted


@pytest.mark.parametrize('typed', ['', None, 'IEEE', 'Gazette of Nowhere', 'TP', 'Journal of the Optical Society of America C'])
def test_a_venue_not_in_the_table_is_not_guessed(typed):
    assert venues.find(typed) is None


def test_every_writing_of_the_table_leads_to_one_venue():
    for line in venues.JOURNALS.strip().splitlines():
        name, short, others = (part.strip() for part in line.split('|'))
        assert {venues.find(form) for form in (name, short, *filter(None, map(str.strip, others.split(';'))))} == {venues.Venue(name, short, 'journal')}, line


BODY = ' A Made-up Title Anne Martin Abstract' + ' word' * 300
@pytest.mark.parametrize('text, wanted', [
    ('OPTICS LETTERS, VOL. 7, NO. 2, JANUARY 2003 61' + BODY, ('Optics Letters', '7', '2', '61--68', '2003')),
    ('1088 JOURNAL OF LIGHTWAVE TECHNOLOGY, VOL. 23, NO. 3, MARCH 2005' + BODY, ('Journal of Lightwave Technology', '23', '3', '1088--1095', '2005')),
    ('IEEE JOURNAL OF QUANTUM ELECTRONICS, VOL. QE-18, NO. 2 , FEBRUARY 1982 259' + BODY, ('IEEE Journal of Quantum Electronics', '18', '2', '259--266', '1982')),
    ('Research Article Vol. 28, No. 3 / 3 February 2020 / Optics Express 2873' + BODY, ('Optics Express', '28', '3', '2873--2880', '2020')),
    (BODY + ' published 13 Jul 2011 18 July 2011 / Vol. 19, No. 15 / OPTICS EXPRESS B244', ('Optics Express', '19', '15', 'B244--B251', '2011')),
    ('676 J. OPT. COMMUN. NETW./VOL. 8, NO. 9/SEPTEMBER 2016' + BODY, ('Journal of Optical Communications and Networking', '8', '9', '676--683', '2016')),
    ('PRL 105, 093604 (2010) PHYSICAL REVIEW LETTERS week ending' + BODY, ('Physical Review Letters', '105', None, '093604', '2010')),
    (BODY + ' ELECTRONICS LETTERS 8th June 2006 Vol. 42 No. 12', ('Electronics Letters', '42', '12', None, '2006')),
    ('JOURNAL OF LATEX CLASS FILES, VOL. 14, NO. 8, AUGUST 2015 1' + BODY, None),
    (BODY + ' [1] A. Durand, “Things,” J. Lightwave Technol., vol. 3, no. 4, pp. 5-6, 2001.' + ' word' * 200, None)])
def test_the_place_printed_on_the_first_page(text, wanted):
    found = header.place(text, 8)
    assert wanted is None and found == {} or tuple(found.get(k) for k in ('journal', 'volume', 'number', 'pages', 'year')) == wanted


def test_the_second_page_names_the_journal():
    assert header.place('A Made-up Title' + BODY, 8, '1234 JOURNAL OF LIGHTWAVE TECHNOLOGY, VOL. 23, NO. 3, MARCH 2005 and so on')['pages'] == '1233--1240'
    assert 'pages' not in header.place('A Made-up Title' + BODY, 8, 'and so on ELECTRONICS LETTERS 8th June 2006 Vol. 42 No. 12')


def test_the_authors_of_the_properties_are_taken_only_when_sure():
    assert header.listed('A.B. Martin;P. Durand', 'Martin') == ['A.B. Martin', 'P. Durand'] == header.listed('A.B. Martin, and P. Durand', 'Martin')
    assert header.listed('A.B. Martin, Jr.;P. Durand', 'Martin')[1:] == ['P. Durand']
    for properties, first in (('P. Durand;A.B. Martin', 'Martin'), ('Martin', 'Martin'), ('IEEE', 'Martin'), ('Martin;Durand', 'Martin'), (None, 'Martin'), ('A. Martin;P. Durand', None)):
        assert header.listed(properties, first) == []


def paper(**more):
    return {'title': 'A Made-up Title on WDM', 'authors': 'Martin', 'venue': 'JLT', 'year': 2005, 'doi': None, 'kind': 'article', 'pages': 8, **more}


def test_a_document_of_the_library():
    head = '1088 JOURNAL OF LIGHTWAVE TECHNOLOGY, VOL. 23, NO. 3, MARCH 2005' + BODY
    (kind, key, f), notes = bibtex.of(paper(), head, 'A.B. Martin;P. Durand')
    assert (kind, key, notes) == ('article', 'AB-Martin2005', []) and (f['author'], f['pages']) == ('Martin, A. B. and Durand, P.', '1088--1095')
    (kind, key, f), notes = bibtex.of(paper())
    assert key == 'Martin2005' and notes == ['only the first author is known', 'volume missing', 'pages missing']
    (kind, key, f), notes = bibtex.of(paper(venue='OFC'), 'M1J.6.pdf OFC 2005 © OSA')
    assert (kind, f['pages']) == ('inproceedings', 'M1J.6') and 'journal' not in f
    (kind, key, f), notes = bibtex.of(paper(venue='ArXiv'), 'arXiv:2101.00001v2 [physics.optics]' + BODY)
    assert (kind, f['eprint'], f['eprinttype']) == ('misc', '2101.00001', 'arxiv')


def test_a_whole_file():
    text, entries_, to_see = bibtex.whole(ROUGH + ROUGH.replace("B-Petit2020", "B-Petti2019"))
    assert (entries_, to_see) == (4, 2) and "% this key is there twice\n@article{A-Martin2016," in text and "% the authors and the year say B-Petit2020\n" in text
    assert [b[1] for b in bibtex.read(text)] == ["A-Martin2016", "B-Petit2020", "A-Martin2016", "B-Petti2019"]


def test_what_the_user_typed_comes_first(tmp_path):
    mine = tmp_path / 'mine.bib'
    mine.write_text('@article{A-Martin2005-WDM, author={Anne Martin and Paul Durand}, title={A made-up title on {WDM}}, journal={J. Light. Tech.}, volume={32}, year={2005}}', 'utf-8')
    own = bibtex.Own([mine, tmp_path / 'gone.bib'])
    (kind, key, f), notes = bibtex.of(paper(doi='10.1000/x'), '1088 JOURNAL OF LIGHTWAVE TECHNOLOGY, VOL. 23, NO. 3, MARCH 2005' + BODY, '', own)
    assert key == 'A-Martin2005-WDM' and f['author'] == 'Martin, Anne and Durand, Paul' and (f['volume'], f['number'], f['pages'], f['doi']) == ('32', '3', '1088--1095', '10.1000/x')
    assert notes == ['volume: 32 in your file, 23 on the page']
    assert bibtex.of(paper(), '', 'A. Martin;Q. Petit', own)[1][-1] == 'other authors in the PDF: Martin, Petit' and not any('other' in n for n in bibtex.of(paper(), '', 'A. Martin;P. Durand', own)[1])
    before = mine.read_bytes()
    mine.write_text(mine.read_text('utf-8').replace('{32}', '{230}'), 'utf-8')
    assert bibtex.of(paper(), '', '', own)[0][2]['volume'] == '230' and before != mine.read_bytes()


# ---- what Crossref answers

WORK = {'type': 'journal-article', 'DOI': '10.1000/Made.Up', 'title': ['A made-up title on <i>WDM</i> &amp; fibres'], 'container-title': ['Journal of Lightwave Technology'], 'volume': '18',
        'issue': '6', 'page': '61-74', 'issued': {'date-parts': [[2015, 12, 1]]}, 'published-print': {'date-parts': [[2016, 3]]}, 'publisher': 'Somebody',
        'author': [{'given': 'Anne B.', 'family': 'Martin'}, {'given': 'P.', 'family': 'DURAND'}, {'name': 'A Company'}]}
PAPER = {'title': 'A made up title on WDM and fib', 'authors': 'Martin', 'venue': 'JLT', 'year': 2016, 'doi': '10.1000/made.up', 'kind': 'article', 'pages': 14}


def test_what_crossref_answers_in_the_one_form():
    (kind, name, f), notes = bibtex.of(PAPER, known=bibtex.registered(WORK))
    assert (kind, name, notes) == ('article', 'AB-Martin2016', [])
    assert f == {'author': 'Martin, Anne B. and Durand, P. and {A Company}', 'title': r'A made-up title on {WDM} \& fibres', 'journal': 'J. Lightwave Technol.', 'volume': '18', 'number': '6',
                 'pages': '61--74', 'year': '2016', 'doi': '10.1000/made.up'}


def test_the_doi_of_another_paper_is_not_believed():
    other = bibtex.registered({**WORK, 'title': ['Something else entirely about lasers']})
    entry, notes = bibtex.of(PAPER, known=other)
    assert entry == bibtex.of(PAPER)[0] and notes[-1] == 'Crossref gives another title to this DOI: Something else entirely about lasers'


def test_what_the_user_typed_is_completed_never_replaced(tmp_path):
    mine = tmp_path / 'mine.bib'
    mine.write_text('@article{A-Martin2016, author={Martin, A. and Dupont, P.}, title={A made-up title on WDM and fibres}, journal={JLT}, number={7}, year={2016}, doi={10.1000/made.up}}', 'utf-8')
    (kind, name, f), notes = bibtex.of(PAPER, own=bibtex.Own([mine]), known=bibtex.registered(WORK))
    assert (name, f['number'], f['volume'], f['pages'], f['author']) == ('A-Martin2016', '7', '18', '61--74', 'Martin, A. and Dupont, P.')
    assert notes == ['number: 7 in your file, 6 at Crossref', 'other authors at Crossref: Martin, Durand, {A Company}']


@pytest.mark.parametrize('work, kind, some', [
    ({'type': 'proceedings-article', 'title': ['T'], 'container-title': ['2022 European Conference on Optical Communication (ECOC)'], 'page': '1-4', 'issued': {'date-parts': [[2022]]}}, 'inproceedings',
     {'booktitle': 'European Conference on Optical Communication', 'pages': '1--4', 'year': '2022'}),
    ({'type': 'proceedings-article', 'title': ['T'], 'container-title': ['2022 27th OptoElectronics and Communications Conference (OECC) and 2022 International Conference on Photonics in Switching and Computing (PSC)']},
     'inproceedings', {'booktitle': 'OptoElectronics and Communications Conference'}),
    ({'type': 'monograph', 'title': ['T'], 'publisher': 'Somebody', 'issued': {'date-parts': [[None]]}, 'editor': [{'family': 'Martin'}]}, 'book', {'publisher': 'Somebody', 'editor': 'Martin'}),
    ({'type': 'something new', 'title': [], 'author': None, 'event': None}, 'misc', {})])
def test_other_kinds(work, kind, some):
    (found, _, f), _ = bibtex.standard((bibtex.registered(work)[0], '', bibtex.registered(work)[1]))
    assert found == kind and some.items() <= f.items()
