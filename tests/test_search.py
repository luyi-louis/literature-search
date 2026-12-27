"""A query and its answer: what is found, in which order, what is lit. Small PDFs made here, whose words are made up or taken from a course."""
import os
from pathlib import Path
import random
import subprocess
import sys

import pytest

from library import search
from library.index import Index
from library.search import folded, parse, spellings
import tinypdf

FILL = 'Several lines about the propagation of light and what is seen at the far end of the line.\n'
A, B, C = 'Top_A/X_Articles', 'Top_B/Y_Books', 'Top_B/Z_Thesis'
PAPER = f'{A}/(2018, Zhang, JLT) Chromatic dispersion estimation.pdf'
OTHER = f'{A}/(2009, Müller, OE) Phase noise of a laser.pdf'
BOOK = f'{B}/(2002, Agrawal, Wiley) Fiber systems.pdf'
THESIS = f'{C}/(Lefèvre, 2021) Égalisation aveugle.pdf'
LOOSE = 'notes on filters.pdf'


@pytest.fixture(scope='module')
def index(tmp_path_factory):
    place = tmp_path_factory.mktemp('search')
    library = place / 'library'
    tinypdf.write(library / PAPER, [FILL + 'We measure the chromatic dispersion.', FILL + 'The estimation is blind.', FILL + 'zeta'])
    tinypdf.write(library / OTHER, [FILL + 'The laser has a phase that walks. Dispersion of a Volterra equaliser.', FILL + 'eta'])
    tinypdf.write(library / BOOK, [FILL + word for word in ['Chromatic matters.', 'Dispersion in fibers.', 'Estimation of loss.', 'Colour centres.', 'zeta'] + ['More.'] * 60])
    tinypdf.write(library / THESIS, [FILL + 'Égalisation aveugle, théorie générale, « bruit » de phase.', FILL + 'Polarisation, l’équation de Manakov.'])
    tinypdf.write(library / LOOSE, [FILL + 'Filters, "quoted" (and) more: 10.1109/JLT.2018.1234567; C+L band, 16-QAM, x_y AND OR NOT NEAR.'])
    index = Index(place / 'private', library)
    index.update()
    yield index
    index.close()


def paths(index, query, **more):
    return [d['path'] for d in index.search(query, **more).documents]


@pytest.mark.parametrize('query, expected', [
    ('volterra', {OTHER}), ('VOLTERRA', {OTHER}), ('Volt', {OTHER}), ('volt ', set()), ('olterra', set()),
    ('egalisation theorie', {THESIS}), ('ÉGALISATION théorie', {THESIS}), ('equation manakov', {THESIS}), ("l'équation", {THESIS}),
    ('chromatic estimation', {PAPER, BOOK}), ('"chromatic dispersion"', {PAPER}), ('"dispersion chromatic"', set()), ('"chromatic disp', {PAPER}), ('"chromatic disp"', set()),
    ('“chromatic dispersion”', {PAPER}), ('dispersion -volterra', {PAPER, BOOK}), ('dispersion -"chromatic dispersion"', {OTHER, BOOK}), ('dispersion -', {PAPER, OTHER, BOOK}),
    ('author:zhang', {PAPER}), ('author:mull', {OTHER}), ('AUTHOR:Müller', {OTHER}), ('author:"lefevre"', {THESIS}), ('author:dispersion', set()), ('author:', {PAPER, OTHER, BOOK, THESIS, LOOSE}),
    ('title:dispersion', {PAPER}), ('title:"phase noise"', {OTHER}), ('venue:wiley', {BOOK}), ('venue:jlt', {PAPER}), ('jlt', {PAPER, LOOSE}), ('-author:zhang chromatic', {BOOK}),
    ('year:2002', {BOOK}), ('year:2002-2010', {BOOK, OTHER}), ('year:2010-', {PAPER, THESIS}), ('year:-2008', {BOOK}), ('dispersion year:2009-2018', {PAPER, OTHER}),
    ('-year:2002 chromatic', {PAPER}), ('year:20', {PAPER, OTHER, BOOK, THESIS, LOOSE}), ('year:2002-20', {PAPER, OTHER, BOOK, THESIS}), ('2018', {PAPER, LOOSE}),
    ('fibre colour', {BOOK}), ('fiber color', {BOOK}), ('"fibre"', set()), ('polarization', {THESIS}), ('equalizer', {OTHER}), ('equaliz', {OTHER}), ('center', {BOOK}),
    ('10.1109/JLT.2018.1234567', {LOOSE}), ('C+L', {LOOSE}), ('16-QAM', {LOOSE}), ('x_y', {LOOSE}), ('(and)', {PAPER, OTHER, BOOK, THESIS, LOOSE}), ('NEAR', {LOOSE}), ('OR NOT', {LOOSE}),
    ('y_books', {BOOK}), ('filters notes', {LOOSE}), ('propagation far', {PAPER, OTHER, BOOK, THESIS, LOOSE}),
])
def test_found(index, query, expected):
    results = index.search(query)
    assert {d['path'] for d in results.documents} == expected and results.total == len(expected)


ODD = ['"', '""', '"""', "'", '*', '-', '--', '-"', '^', ':', '(', ')', '((', '{title} : x', 'title:', 'title:*', 'a*b', 'NEAR(a b, 5)', 'AND', 'a AND', 'NOT', '+', '\\', '\0', 'a\0b',
       '%', '_', ';DROP TABLE page', '😀', 'x😀y', '\ud800', '"a" "b', 'year:', 'year:-', 'year:99999', 'year:0000', 'year:abcd', 'body:x', 'rowid:1', '日本語', 'ﬁbre', 'e\u0301te', '\u0301',
       'a' * 5000, 'word ' * 500, '-' * 300, '"' * 301, '\n\t', '½', '²', 'µ', '«»']


@pytest.mark.parametrize('query', ODD)
def test_no_query_is_an_error(index, query):
    for typed in (query, f'dispersion {query}', f'{query} dispersion'):
        check(index.search(typed))
        for d in index.search(typed).documents[:1]:
            index.document(d['id'], typed)


def test_a_thousand_queries_at_random(index):
    dice = random.Random(1)
    pieces = ['dispersion', 'chromatic', 'fib', 'é', 'title', 'author', 'year', '20', '2002', *'"\'-:*()+^{}\\/ .,\0«»&|~é½ \u0301']
    for _ in range(1000):
        check(index.search(''.join(dice.choice(pieces) for _ in range(dice.randint(1, 9)))))


def check(results):
    """What every answer holds: each range lit is in its text, in order, on whole words."""
    assert results.total >= len(results.documents) and {type(n) for f in results.facets.values() for n in [x['count'] for x in f]} <= {int}
    for d in results.documents:
        assert len(d['passages']) <= 3 and d['found'] == sorted(set(d['found'])) and {p['page'] for p in d['passages']} <= set(d['found'])
        for text, lit in [(d['title'], d['title_lit'])] + [(p['text'], p['lit']) for p in d['passages']]:
            assert len(text) < 400 and all(0 <= s < e <= len(text) for s, e in lit) and all(a[1] < b[0] for a, b in zip(lit, lit[1:]))
            assert all((s == 0 or not text[s - 1].isalnum()) and (e == len(text) or not text[e].isalnum()) for s, e in lit)
            assert not text or max(text) <= '\uffff'


def lit(text, ranges):
    return [text[s:e] for s, e in ranges]


def test_what_is_lit(index):
    (d,) = index.search('egalisation "theorie generale" de phas').documents
    assert lit(d['title'], d['title_lit']) == ['Égalisation']
    (p,) = d['passages']
    assert p['page'] == 1 and lit(p['text'], p['lit']) == ['Égalisation', 'théorie générale', 'de', 'phase']
    assert p['text'].startswith('… ') and not p['text'].endswith('…')
    (d,) = index.search('author:zhang zeta').documents
    assert d['title_lit'] == [] and [(p['page'], lit(p['text'], p['lit'])) for p in d['passages']] == [(3, ['zeta'])]
    assert all(d['passages'] == [] and d['title_lit'] == [] for d in index.search('').documents)


def test_the_title_comes_first_then_the_page_that_holds_all_then_the_rest(index):
    assert paths(index, 'dispersion')[0] == PAPER
    assert paths(index, 'phase') == [OTHER, THESIS]
    assert paths(index, 'dispersion volterra') == [OTHER]
    assert paths(index, 'zeta') == [PAPER, BOOK]                            # one page in three, one page in sixty-five
    assert paths(index, 'chromatic dispersion estimation') == [PAPER, BOOK]


def test_words_that_are_nearly_everywhere(index, monkeypatch):
    """Over a number of pages they are counted, not weighed: the same documents, the title first."""
    queries = ['dispersion', 'propagation light', 'propagation volterra', 'chromatic dispersion estimation', 'title:dispersion light']
    before = [paths(index, q) for q in queries]
    monkeypatch.setattr(search, 'TOO_MANY', 2)
    after = [index.search(q) for q in queries]
    assert [sorted(p) for p in before] == [sorted(d['path'] for d in r.documents) for r in after] and after[0].documents[0]['path'] == PAPER
    for results in after:
        check(results)
        assert all(d['passages'] and d['passages'][0]['lit'] for d in results.documents)


@pytest.fixture(scope='module')
def ranked(tmp_path_factory):
    place = tmp_path_factory.mktemp('ranked')
    library = place / 'library'
    names = {'title': '(2010, Bo, OE) Quasar study.pdf', 'author': '(2010, Quasar, OE) A study.pdf', 'venue': '(2010, Bo, Quasar) B study.pdf', 'path': 'quasar folder/(2010, Bo, OE) C study.pdf',
             'long': '(2010, Bo, OE) G study.pdf', 'short': '(2009, Bo, OE) H study.pdf', 'text': '(2010, Bo, OE) D study.pdf', 'page': '(2010, Bo, OE) E study.pdf', 'spread': '(2010, Bo, OE) F study.pdf',
             'beside': '(2008, Bo, OE) I study.pdf', 'apart': '(2010, Bo, OE) J study.pdf'}
    pages = {'text': [FILL + 'Quasar. ' * 9] * 3, 'page': [FILL, FILL + 'A pulsar and a magnetar.', FILL], 'spread': [FILL + 'Pulsar. ' * 9, FILL + 'Magnetar. ' * 9, FILL],
             'beside': [FILL + 'Corona xk. Light goes on.'], 'apart': [FILL + 'Xk light goes on. Corona.'], 'long': [FILL] * 30 + [FILL + 'Nebula. ' * 4] + [FILL] * 30, 'short': [FILL, FILL + 'Nebula. ' * 2 + 'Meteor.', FILL + 'Nebula. ' * 2 + 'Comet.', FILL + 'Nebula. Comet and asteroid.']}
    for key, name in names.items():
        tinypdf.write(library / name, pages.get(key, [FILL + key]), subject='10.1364/OE.26.012345' if key == 'short' else None)
    index = Index(place / 'private', library)
    index.update()
    yield index, {v: k for k, v in names.items()}
    index.close()


def test_where_a_word_stands(ranked):
    index, key = ranked
    assert [key[p] for p in paths(index, 'quasar')] == ['title', 'author', 'venue', 'text', 'path'] or \
           [key[p] for p in paths(index, 'quasar')] == ['title', 'author', 'venue', 'path', 'text']
    assert [key[p] for p in paths(index, 'pulsar magnetar')] == ['page', 'spread']
    assert [key[p] for p in paths(index, 'nebula')] == ['short', 'long']               # a book does not win by its length
    assert [key[p] for p in paths(index, 'corona xk')] == ['beside', 'apart'] == [key[p] for p in paths(index, 'corona xk light')]      # as typed, two letters too
    (d,) = index.search('meteor comet asteroid').documents
    assert [p['page'] for p in d['passages']] == [4, 2, 3]                             # no page holds all: those with the most of them first
    assert [key[p] for p in paths(index, '10.1364/OE.26.012345')] == ['short']         # the DOI is in the data of the PDF, not in its text


def test_the_filters_and_what_they_leave_to_choose(index):
    results = index.search('dispersion')
    assert results.total == 3
    assert results.facets == {'kind': [{'value': 'article', 'count': 2}, {'value': 'book', 'count': 1}],
                              'folder': [{'value': 'Top_A', 'count': 2}, {'value': 'Top_B', 'count': 1}],
                              'decade': [{'value': 2010, 'count': 1}, {'value': 2000, 'count': 2}], 'state': [], 'starred': []}
    book = index.search('dispersion', kind='book')
    assert [d['path'] for d in book.documents] == [BOOK] and book.facets['kind'] == results.facets['kind']
    assert book.facets['folder'] == [{'value': 'Top_B', 'count': 1}] and book.facets['decade'] == [{'value': 2000, 'count': 1}]
    assert paths(index, '', folder='Top_B', sort='title') == [THESIS, BOOK] and paths(index, '', folder=B) == [BOOK] and paths(index, '', folder='Top') == []
    assert paths(index, '', folder='') == [LOOSE] and paths(index, '', years=(2002, 2009), sort='year') == [BOOK, OTHER] and paths(index, '', years=(2019, None)) == [THESIS]
    assert paths(index, '', years=(None, None), limit=None, sort='year') == [BOOK, OTHER, PAPER, THESIS, LOOSE]
    ids = [d['id'] for d in index.search('', years=(2002, 2009)).documents]
    assert set(paths(index, '', ids=ids)) == {BOOK, OTHER} and paths(index, 'volterra', ids=ids) == [OTHER] and paths(index, '', ids=[]) == []
    assert index.search('dispersion', starred=ids, kind='article').facets['starred'] == [{'value': True, 'count': 1}] == index.search('dispersion', starred=ids, ids=ids, kind='article').facets['starred']
    assert paths(index, '', years='none') == [LOOSE] and index.search('propagation', years='none').facets['decade'] == index.search('propagation').facets['decade']
    assert paths(index, '', kind='course') == [] and index.search('', kind='course').facets['kind'][0] == {'value': 'article', 'count': 2}


@pytest.mark.parametrize('sort, expected', [
    ('relevance', [THESIS, PAPER, OTHER, BOOK, LOOSE]), ('year', [BOOK, OTHER, PAPER, THESIS, LOOSE]), ('-year', [THESIS, PAPER, OTHER, BOOK, LOOSE]),
    ('title', [PAPER, THESIS, BOOK, LOOSE, OTHER]), ('-title', [OTHER, LOOSE, BOOK, THESIS, PAPER]), ('authors', [BOOK, THESIS, OTHER, PAPER, LOOSE]),
    ('-authors', [PAPER, OTHER, THESIS, BOOK, LOOSE]), ('venue', [PAPER, OTHER, BOOK, THESIS, LOOSE]), ('-pages', [BOOK, PAPER, THESIS, OTHER, LOOSE]),
    ('folder', [LOOSE, OTHER, PAPER, BOOK, THESIS])])
def test_sorted(index, sort, expected):
    assert paths(index, '', sort=sort) == expected


def test_pages_of_results(index):
    whole = paths(index, 'propagation', limit=None)
    assert whole == paths(index, 'propagation', limit=2) + paths(index, 'propagation', limit=2, offset=2) + paths(index, 'propagation', limit=2, offset=4)
    assert index.search('propagation', limit=0).total == 5 == index.search('propagation', limit=2, offset=100).total
    with pytest.raises(ValueError):
        index.search('', sort='size; DROP')


@pytest.mark.parametrize('query, offered', [
    ('propagtion', 'propagation'), ('propagation sevral', 'propagation several'), ('author:zhang propagaiton', 'author:zhang propagation'), ('Propagatoin light', 'propagation light'),
    ('propagation', None), ('xqzjwvkk', None), ('propagtion xqzjwvkk', None), ('volterra zeta', None), ('"propagtion of"', None), ('-propagation', None), ('', None)])
def test_did_you_mean(index, query, offered):
    results = index.search(query)
    assert results.did_you_mean == offered
    if offered:
        assert results.total == 0 and index.search(offered).total
    assert index.search('propagation', kind='course').did_you_mean is None      # the filter empties it, not the word


def test_a_document(index):
    (found,) = index.search('author:agrawal').documents
    d = index.document(found['id'], 'more propagation')
    assert {k: v for k, v in d.items() if k not in ('doi', 'pdf_title', 'pdf_authors', 'modified', 'own_title', 'own_authors', 'own_year', 'same', 'found', 'passages', 'title_lit')} == {k: v for k, v in found.items() if k not in ('found', 'passages', 'title_lit')}
    assert [p['page'] for p in d['passages']] == d['found'] == list(range(6, 66))
    assert [d[k] for k in ('doi', 'pdf_title', 'pdf_authors', 'own_title', 'own_authors', 'own_year', 'same')] == [None] * 6 + [[]] and len(d['modified']) == 10
    # no page holds both words: the pages of each
    assert [p['page'] for p in index.document(found['id'], 'colour zeta')['passages']] == [4, 5]
    assert index.document(found['id'])['passages'] == [] and index.document('nothing') is None


def test_bibtex(index):
    def of(query):
        return index.bibtex(index.search(query).documents[0]['id'])
    assert of('author:zhang').startswith('@article{Zhang2018,\n    author       = {Zhang},\n    title        = {Chromatic dispersion estimation},\n    journal      = {J. Lightwave Technol.},\n')
    assert of('author:lefevre') == '@phdthesis{Lefevre2021,\n    author       = {Lefèvre},\n    title        = {Égalisation aveugle},\n    year         = {2021}\n}\n'
    assert of('author:agrawal').startswith('@book{Agrawal2002,') and 'publisher    = {Wiley}' in of('author:agrawal')
    assert of('filters') == '@misc{Notes,\n    title        = {notes on filters}\n}\n'


def test_spellings():
    for british, american in (('fibre', 'fiber'), ('fibres', 'fibers'), ('centred', 'centered'), ('equaliser', 'equalizer'), ('synchronisation', 'synchronization'), ('colour', 'color'),
                              ('behaviour', 'behavior'), ('modelling', 'modeling'), ('labelled', 'labeled'), ('analyse', 'analyze'), ('analogue', 'analog')):
        assert american in spellings(british) and british in spellings(american), (british, american)
    assert spellings('four') == ('four',) and spellings('noise')[0] == 'noise'
    assert 'equaliz' in spellings('equalis', True) and 'equalisat' in spellings('equalizat', True)


def test_folded_keeps_the_places():
    text = 'Été İstanbul œuvre ß ﬁ À'
    assert len(folded(text)) == len(text) and folded(text).startswith('ete istanbul ')


def test_the_parts_of_a_query():
    clauses, wanted, unwanted = parse('one "two three" -four author:Five year:2001-2003 -year:2002 si')
    assert [(c.words, c.column, c.unwanted, c.unfinished, c.exact) for c in clauses] == [
        (('one',), None, False, False, False), (('two', 'three'), None, False, False, True), (('four',), None, True, False, False), (('five',), 'authors', False, False, False),
        (('si',), None, False, True, False)]
    assert wanted == [(2001, 2003)] and unwanted == [(2002, 2002)]


def test_from_the_command_line(index):
    def run(*words):
        return subprocess.run([sys.executable, '-B', '-m', 'library', *words], capture_output=True, text=True,
                              env=os.environ | {'PYTHONPATH': str(Path(__file__).parents[1] / 'src'), 'BIB_PRIVATE': str(index.place), 'BIB_LIBRARY': str(index.library)})
    assert 'Report(added=0' in run('update').stdout and run('overview').stdout.startswith('{\n "documents": 5')
    found = run('search', 'volterra').stdout
    assert found.startswith('1 documents') and 'Phase noise of a laser' in found and found.endswith(' p. 1\n')
    id = index.search('volterra').documents[0]['id']
    assert '"authors": "Müller"' in run('show', id).stdout and run('show', 'nothing').returncode == 1
